from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from firebase_admin import exceptions

from cekrir.config import Settings
from cekrir.db.model import FcmDevice
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.main import create_app
from cekrir.middleware import RequirePermission
from cekrir.routers.notifications import router
from cekrir.services.push_notifications import (
    PushLocationNotFound,
    PushNotificationPublisher,
    PushTestUnavailable,
    list_devices,
)


def test_fcm_test_sends_to_registered_device_and_returns_firebase_message_id():
    settings = Settings(_env_file=None, firebase_credentials_file="firebase-test.json")
    publisher = PushNotificationPublisher(settings, Mock())
    user_id, device_id = uuid4(), uuid4()
    session = Mock()
    session.scalar.return_value = FcmDevice(id=device_id, user_id=user_id, token="device-token")
    with (
        patch.object(publisher, "_app", return_value=Mock()),
        patch(
            "cekrir.services.push_notifications.messaging.send",
            return_value="projects/test/messages/123",
        ) as send,
    ):
        assert publisher.send_test(session, user_id, device_id) == "projects/test/messages/123"
    message = send.call_args.args[0]
    assert message.token == "device-token"
    assert message.notification.title == "Cekrir test notification"
    assert message.data == {"type": "fcm.test"}
    params = session.scalar.call_args.args[0].compile().params
    assert user_id in params.values() and device_id in params.values()


def test_fcm_test_checks_ownership_and_propagates_failure_safely():
    publisher = PushNotificationPublisher(
        Settings(_env_file=None, firebase_credentials_file="fake"), Mock()
    )
    session = Mock()
    session.scalar.return_value = None
    with patch("cekrir.services.push_notifications.messaging.send") as send:
        with pytest.raises(PushLocationNotFound):
            publisher.send_test(session, uuid4(), uuid4())
        send.assert_not_called()
    session.scalar.return_value = FcmDevice(token="private-token")
    with (
        patch.object(publisher, "_app", return_value=Mock()),
        patch(
            "cekrir.services.push_notifications.messaging.send",
            side_effect=exceptions.UnavailableError("private detail"),
        ),
    ):
        with pytest.raises(PushTestUnavailable, match="Firebase could not accept"):
            publisher.send_test(session, uuid4(), uuid4())


def test_fcm_test_api_requires_permission_and_staging():
    app = FastAPI()
    app.include_router(router)
    push = Mock()
    push.send_test.return_value = "projects/test/messages/123"
    app.state.notification_publisher = SimpleNamespace(push=push)
    app.state.settings = Settings(_env_file=None)
    app.dependency_overrides[get_session] = lambda: Mock()
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    client = TestClient(app)
    url = f"/api/v1/notifications/fcm/{uuid4()}/test"
    assert client.post(url).status_code == 401
    for route in router.routes:
        for dep in getattr(route, "dependencies", []):
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    assert client.post(url).status_code == 404
    push.send_test.assert_not_called()
    app.state.settings = Settings(_env_file=None, environment="staging")
    response = client.post(url)
    assert response.status_code == 200
    assert response.json() == {
        "status": "accepted_by_fcm",
        "message_id": "projects/test/messages/123",
    }
    push.send_test.side_effect = PushTestUnavailable("Firebase unavailable")
    assert client.post(url).status_code == 503


def test_list_fcm_devices_groups_locations_and_never_selects_tokens():
    device1, device2, user = uuid4(), uuid4(), uuid4()
    location1, location2 = uuid4(), uuid4()
    session = Mock()
    session.execute.return_value = [
        (device1, user, "owner@example.test", location1),
        (device1, user, "owner@example.test", location2),
        (device2, user, "owner@example.test", None),
    ]
    devices = list_devices(session, 10, 5)
    assert devices[0]["location_ids"] == [location1, location2]
    assert devices[1]["location_ids"] == []
    assert all("token" not in device for device in devices)
    query = session.execute.call_args.args[0]
    assert "token" not in str(query).lower()
    assert set(query.compile().params.values()) >= {10, 5}


def test_list_fcm_api_only_allows_admin_permission():
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_session] = lambda: Mock()

    @app.middleware("http")
    async def principal(request, call_next):
        if request.headers.get("test-role") == "admin":
            request.state.principal = {"permissions": {"users:read"}}
        elif request.headers.get("test-role") == "member":
            request.state.principal = {"permissions": {"notifications:read"}}
        return await call_next(request)

    client = TestClient(app)
    assert client.get("/api/v1/notifications/fcm").status_code == 401
    assert (
        client.get("/api/v1/notifications/fcm", headers={"test-role": "member"}).status_code == 403
    )
    with patch("cekrir.services.push_notifications.list_devices", return_value=[]) as listing:
        response = client.get(
            "/api/v1/notifications/fcm?limit=20&offset=3", headers={"test-role": "admin"}
        )
    assert response.json() == []
    assert listing.call_args.args[1:] == (20, 3)


def test_fcm_list_works_with_main_app_permission_middleware():
    app = create_app(settings=Settings(_env_file=None), engine=Mock())
    app.dependency_overrides[get_session] = lambda: Mock()
    client = TestClient(app)
    principal = {"id": str(uuid4()), "permissions": {"users:read"}}
    with (
        patch("cekrir.middleware.role_permissions.authenticate_token", return_value=principal),
        patch("cekrir.services.push_notifications.list_devices", return_value=[]),
    ):
        response = client.get(
            "/api/v1/notifications/fcm?limit=100&offset=0",
            headers={"Authorization": "Bearer admin-test-token"},
        )
    assert response.status_code == 200
    assert response.json() == []
