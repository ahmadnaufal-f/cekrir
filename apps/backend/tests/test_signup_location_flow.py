from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from cekrir.config import Settings
from cekrir.db.model import CctvCamera, Location, User
from cekrir.db.model.location_device import LocationInvitation
from cekrir.main import create_app


@pytest.fixture
def api(database_url, monkeypatch):
    settings = Settings(
        _env_file=None,
        DATABASE_URL=database_url,
        smtp_host="test.invalid",
        smtp_from="test@example.com",
        verification_url="https://test.invalid/verify",
    )
    app = create_app(settings=settings)
    client = TestClient(app)
    mail = Mock()
    monkeypatch.setattr("cekrir.services.accounts.send_verification_email", mail)
    monkeypatch.setattr("cekrir.services.accounts.send_email", Mock())

    created = []

    def signup(email=None):
        email = email or f"{uuid4()}@example.test"
        creds = {"email": email, "password": "test-password-strong"}
        assert (
            client.post("/api/v1/auth/register", json={**creds, "full_name": "Test"}).status_code
            == 201
        )
        created.append(email)
        token = mail.call_args.args[2]
        assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
        data = client.post("/api/v1/auth/login", json=creds).json()
        return data, {"Authorization": "Bearer " + data["access_token"]}

    yield client, signup
    with app.state.session_factory.begin() as session:
        users = select(User.id).where(User.email.in_(created))
        session.execute(delete(Location).where(Location.admin_user_id.in_(users)))
        session.execute(delete(User).where(User.email.in_(created)))
    client.close()
    app.state.engine.dispose()


def test_signup_invites_and_session_access(api):
    client, signup = api
    owner, auth = signup()
    path = "/api/v1/locations"
    invites = path + "/" + owner["location_id"] + "/invitations"
    assert client.get("/api/v1/auth/users", headers=auth).status_code == 403
    email = f"{uuid4()}@example.test"
    invite = client.post(invites, json={"email": email.upper()}, headers=auth).json()
    member, member_auth = signup(email)
    assert member["location_id"] == owner["location_id"]
    assert member["user"]["role"] == "member"
    accept = path + "/invitations/" + invite["id"] + "/accept"
    assert client.post(accept, headers=member_auth).status_code == 200

    other, other_auth = signup()
    assert other["user"]["role"] == "admin"
    assert (
        client.put(
            f"{path}/{owner['location_id']}/members/{other['user']['id']}", headers=auth
        ).status_code
        == 403
    )
    assert client.get(path, headers=other_auth).json()[0]["id"] == other["location_id"]
    invitation = client.post(invites, json={"email": other["user"]["email"]}, headers=auth).json()
    push_path = "/api/v1/notifications/fcm"
    registration = {"location_id": other["location_id"], "token": uuid4().hex}
    assert client.post(push_path, headers=other_auth, json=registration).status_code == 200
    preview = client.get(path + "/invitations", headers=other_auth).json()
    assert preview["owned_locations"][0]["can_remove"]
    assert preview["invitations"][0]["location_id"] == owner["location_id"]
    accept = path + "/invitations/" + invitation["id"] + "/accept"
    assert client.post(accept, headers=member_auth).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        assert list(
            pool.map(lambda _: client.post(accept, headers=other_auth).status_code, range(2))
        ) == [200, 200]
    assert client.get(path, headers=other_auth).status_code == 403
    assert client.post(push_path, headers=other_auth, json=registration).status_code == 404
    updated = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": other["refresh_token"]}
    ).json()
    assert (updated["user"]["role"], updated["location_id"]) == ("member", owner["location_id"])
    with client.app.state.session_factory() as session:
        assert not session.scalar(
            select(Location)
            .join(User, Location.admin_user_id == User.id)
            .where(User.email == other["user"]["email"])
        )


def test_multiple_invitations_and_configured_location(api):
    client, signup = api
    a, ha = signup()
    b, hb = signup()
    path = "/api/v1/locations"
    email = f"{uuid4()}@example.test"

    def invite(location, headers, email):
        return client.post(
            f"{path}/{location}/invitations", headers=headers, json={"email": email}
        ).json()["id"]

    first = invite(a["location_id"], ha, email)
    second = invite(b["location_id"], hb, email)
    person, hp = signup(email)
    assert person["location_id"] is None
    choices = client.get(path + "/invitations", headers=hp).json()["invitations"]
    assert {item["id"] for item in choices} == {first, second}
    assert (
        client.delete(f"{path}/{a['location_id']}/invitations/{first}", headers=ha).status_code
        == 204
    )
    assert client.post(f"{path}/invitations/{first}/accept", headers=hp).status_code == 404
    assert client.post(f"{path}/invitations/{second}/accept", headers=hp).status_code == 200
    invite_a = invite(b["location_id"], hb, a["user"]["email"])
    assert client.post(f"{path}/{a['location_id']}/esp/credentials", headers=ha).status_code == 200
    assert client.post(f"{path}/invitations/{invite_a}/accept", headers=ha).status_code == 409


def test_expired_invite_does_not_override_personal_signup(api):
    client, signup = api
    owner, auth = signup()
    email = f"{uuid4()}@example.test"
    path = "/api/v1/locations"
    invitation = client.post(
        f"{path}/{owner['location_id']}/invitations", headers=auth, json={"email": email}
    ).json()
    with client.app.state.session_factory.begin() as session:
        session.get(LocationInvitation, UUID(invitation["id"])).expires_at = datetime.now(
            UTC
        ) - timedelta(seconds=1)
    person, headers = signup(email)
    assert person["user"]["role"] == "admin"
    assert person["location_id"] != owner["location_id"]
    assert (
        client.post(f"{path}/invitations/{invitation['id']}/accept", headers=headers).status_code
        == 404
    )


def test_capture_and_tracking(api, monkeypatch):
    from cryptography.fernet import Fernet
    from pydantic import SecretStr

    client, signup = api
    owner, auth = signup()
    _, outsider = signup()

    device = uuid4().hex
    key = Fernet.generate_key()
    cipher = Fernet(key)
    client.app.state.settings.cctv_encryption_key = SecretStr(key.decode())
    loc = UUID(owner["location_id"])
    with client.app.state.session_factory.begin() as session:
        camera = CctvCamera(
            location_id=loc,
            name="Entry",
            tuya_device_id=device,
            stream_url_encrypted=cipher.encrypt(b"rtsp://camera.local/stream").decode(),
            username_encrypted=cipher.encrypt(b"admin").decode(),
            password_encrypted=cipher.encrypt(b"secret").decode(),
        )
        session.add(camera)
        session.flush()
        path = f"/api/v1/locations/{loc}/cctv/{camera.id}/capture"
        cloud_camera = CctvCamera(location_id=loc, name="Cloud only", tuya_device_id=uuid4().hex)
        session.add(cloud_camera)
        session.flush()
        cloud_path = f"/api/v1/locations/{loc}/cctv/{cloud_camera.id}/capture"
    capturer = Mock(return_value=b"jpeg")
    monkeypatch.setattr("cekrir.routers.locations.capture_jpeg", capturer)
    assert client.post(path, headers=outsider).status_code == 404
    assert client.post(cloud_path, headers=auth).status_code == 409
    capturer.assert_not_called()
    client.app.state.settings.cctv_encryption_key = SecretStr(Fernet.generate_key().decode())
    assert client.post(path, headers=auth).status_code == 409
    capturer.assert_not_called()
    client.app.state.settings.cctv_encryption_key = SecretStr(key.decode())
    response = client.post(path, headers=auth)
    assert (response.content, response.headers["content-type"]) == (b"jpeg", "image/jpeg")
    capturer.assert_called_once_with("rtsp://camera.local/stream", "admin", "secret")
    lookup = Mock(return_value={"summary": {}, "detail": {}, "history": [{"desc": "Delivered"}]})
    monkeypatch.setattr("cekrir.services.binderbyte.check_tracking", lookup)
    result = client.post(
        "/api/v1/tracking/binderbyte", headers=auth, json={"resi_number": "spx12345"}
    )
    assert result.json()["history"] == [{"desc": "Delivered"}]
    assert lookup.call_args.args[1].courier == "spx"
