from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from cekrir.config import Settings
from cekrir.db.model import EspDevice
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.middleware import RequirePermission
from cekrir.routers.detections import device_router
from cekrir.routers.locations import router as location_router
from cekrir.services import devices, esp_cctv_capture, location_management


def client_for(tmp_path):
    app = FastAPI()
    app.include_router(device_router)
    app.include_router(location_router)
    app.state.settings = Settings(
        _env_file=None,
        environment="staging",
        staging_allow_unauthenticated_esp=True,
        cctv_photo_dir=tmp_path,
    )
    location_id = uuid4()
    session = Mock()
    session.get.return_value = EspDevice(device_id="esp-1", location_id=location_id)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    for route in location_router.routes:
        for dep in getattr(route, "dependencies", []):
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    return TestClient(app), session, location_id


def test_esp_queues_only_cctv_at_its_location_and_owner_can_read(tmp_path):
    client, session, location_id = client_for(tmp_path)
    camera_id = uuid4()
    frame = b"\xff\xd8jpeg\xff\xd9"
    with (
        patch("cekrir.services.devices._cctv_at_location", return_value=Mock()) as find_camera,
        patch(
            "cekrir.services.devices.camera_connection",
            return_value=("rtsp://camera/live", "user", "pass"),
        ),
        patch("cekrir.services.esp_cctv_capture.capture_jpeg", return_value=frame),
    ):
        response = client.post(f"/api/v1/devices/esp-1/cctv/{camera_id}/capture")
        assert response.status_code == 202
        capture_id = response.json()["capture_id"]
        assert find_camera.call_args.args[1:] == (location_id, camera_id)
        with patch("cekrir.services.location_management._owned_location"):
            image = client.get(
                f"/api/v1/locations/{location_id}/cctv/{camera_id}/captures/{capture_id}"
            )
        assert image.status_code == 200
        assert image.content == frame
        assert image.headers["content-type"] == "image/jpeg"
    assert session.commit.called


def test_wrong_location_and_missing_camera_are_rejected(tmp_path):
    client, session, location_id = client_for(tmp_path)
    camera_id = uuid4()
    with patch("cekrir.services.devices._cctv_at_location", side_effect=devices.DeviceNotFound):
        assert client.post(f"/api/v1/devices/esp-1/cctv/{camera_id}/capture").status_code == 404
    session.get.return_value = None
    assert client.post(f"/api/v1/devices/unknown/cctv/{camera_id}/capture").status_code == 404
    with patch(
        "cekrir.services.location_management._owned_location",
        side_effect=location_management.LocationResourceNotFound,
    ):
        assert (
            client.get(
                f"/api/v1/locations/{location_id}/cctv/{camera_id}/captures/{uuid4()}"
            ).status_code
            == 404
        )


def test_capture_failure_does_not_leave_a_jpeg(tmp_path):
    path = esp_cctv_capture.snapshot_path(tmp_path, uuid4(), uuid4(), uuid4())
    with patch(
        "cekrir.services.esp_cctv_capture.capture_jpeg", side_effect=esp_cctv_capture.CaptureError
    ):
        esp_cctv_capture.capture_snapshot(path, "rtsp://camera", "user", "pass")
    assert not path.exists()
