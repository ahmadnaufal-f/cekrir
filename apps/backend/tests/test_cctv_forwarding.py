import json
from io import BytesIO
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from cekrir.config import Settings
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.main import create_app
from cekrir.middleware import RequirePermission
from cekrir.routers.locations import router as location_router
from cekrir.services import devices, esp_cctv_capture


def jpeg(color="white"):
    data = BytesIO()
    Image.new("RGB", (8, 8), color).save(data, format="JPEG")
    return data.getvalue()


def test_forward_targets_load_from_environment(monkeypatch):
    local_camera, vm_location, vm_camera = uuid4(), uuid4(), uuid4()
    monkeypatch.setenv("CEKRIR_CCTV_FORWARD_BASE_URL", "https://vm.example.test")
    monkeypatch.setenv("CEKRIR_CCTV_FORWARD_INGEST_KEY", "vm-key")
    monkeypatch.setenv(
        "CEKRIR_CCTV_FORWARD_TARGETS",
        json.dumps({str(local_camera): {
            "location_id": str(vm_location), "camera_id": str(vm_camera),
        }}),
    )
    settings = Settings(_env_file=None)
    assert settings.cctv_forward_targets[local_camera].location_id == vm_location
    assert settings.cctv_forward_targets[local_camera].camera_id == vm_camera


def test_vm_upload_requires_key_matches_location_and_is_idempotent(tmp_path):
    app = create_app(
        settings=Settings(_env_file=None, ingest_api_key="test-key", cctv_photo_dir=tmp_path),
        engine=Mock(),
    )
    app.dependency_overrides[get_session] = lambda: Mock()
    client = TestClient(app)
    location_id, camera_id, capture_id = uuid4(), uuid4(), uuid4()
    url = f"/api/v1/locations/{location_id}/cctv/{camera_id}/captures/{capture_id}"
    headers = {"X-Ingest-Key": "test-key", "Content-Type": "image/jpeg"}
    assert (
        client.put(url, content=jpeg(), headers={"Content-Type": "image/jpeg"}).status_code == 401
    )
    with patch("cekrir.services.devices._cctv_at_location", return_value=Mock()) as lookup:
        first = client.put(url, content=jpeg(), headers=headers)
        again = client.put(url, content=jpeg(), headers=headers)
        conflict = client.put(url, content=jpeg("black"), headers=headers)
        invalid = client.put(url, content=b"invalid", headers=headers)
    assert first.status_code == again.status_code == 200
    assert first.json()["created"] is True
    assert again.json()["created"] is False
    assert conflict.status_code == 409
    assert invalid.status_code == 422
    assert lookup.call_args.args[1:] == (location_id, camera_id)
    path = esp_cctv_capture.snapshot_path(tmp_path, location_id, camera_id, capture_id)
    assert path.read_bytes() == jpeg()
    with patch("cekrir.services.devices._cctv_at_location", side_effect=devices.DeviceNotFound):
        assert client.put(url, content=jpeg(), headers=headers).status_code == 404


def test_capture_forwards_using_vm_mapping_and_preserves_local_copy(tmp_path):
    local_location, local_camera, cloud_location, cloud_camera, capture_id = (
        uuid4() for _ in range(5)
    )
    settings = Settings(
        _env_file=None,
        cctv_photo_dir=tmp_path,
        cctv_forward_base_url="https://vm.example.test",
        cctv_forward_ingest_key="vm-key",
        cctv_forward_targets={
            local_camera: {"location_id": cloud_location, "camera_id": cloud_camera}
        },
    )
    path = esp_cctv_capture.snapshot_path(tmp_path, local_location, local_camera, capture_id)
    image = jpeg()
    response = httpx.Response(200, request=httpx.Request("PUT", "https://vm.example.test"))
    with (
        patch("cekrir.services.esp_cctv_capture.capture_jpeg", return_value=image),
        patch("cekrir.services.esp_cctv_capture.httpx.put", return_value=response) as put,
    ):
        esp_cctv_capture.capture_snapshot(
            path, "rtsp://camera/stream", "user", "password", settings, local_camera, capture_id
        )
    assert path.read_bytes() == image
    assert put.call_args.args[0] == (
        f"https://vm.example.test/api/v1/locations/{cloud_location}/cctv/"
        f"{cloud_camera}/captures/{capture_id}"
    )
    assert put.call_args.kwargs["headers"]["X-Ingest-Key"] == "vm-key"
    assert put.call_args.kwargs["content"] == image


def test_location_capture_returns_jpeg_and_schedules_forward(tmp_path):
    local_location, local_camera, vm_location, vm_camera = (uuid4() for _ in range(4))
    app = FastAPI()
    app.include_router(location_router)
    app.state.settings = Settings(
        _env_file=None,
        cctv_photo_dir=tmp_path,
        cctv_forward_base_url="https://vm.example.test",
        cctv_forward_ingest_key="vm-key",
        cctv_forward_targets={local_camera: {"location_id": vm_location, "camera_id": vm_camera}},
    )
    app.dependency_overrides[get_session] = lambda: Mock()
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    for route in location_router.routes:
        for dep in getattr(route, "dependencies", []):
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    with (
        patch("cekrir.services.location_management._owned_location"),
        patch("cekrir.services.devices._cctv_at_location", return_value=Mock()),
        patch(
            "cekrir.services.devices.camera_connection", return_value=("rtsp://camera", "u", "p")
        ),
        patch("cekrir.routers.locations.capture_jpeg", return_value=jpeg()),
        patch("cekrir.services.esp_cctv_capture.forward_snapshot") as forward,
    ):
        result = TestClient(app).post(
            f"/api/v1/locations/{local_location}/cctv/{local_camera}/capture"
        )
    assert result.status_code == 200
    assert result.content == jpeg()
    assert forward.call_args.args[1] == local_camera
    assert str(forward.call_args.args[2]) == result.headers["x-capture-id"]
