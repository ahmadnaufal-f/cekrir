from io import BytesIO
from unittest.mock import Mock, patch
from uuid import uuid4

import httpx
import pytest
import zxingcpp
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from cekrir.config import Settings
from cekrir.db.model import EspDevice, Payment
from cekrir.db.session import get_session
from cekrir.dependencies import get_detection_settings, get_provider, get_publisher, get_user_id
from cekrir.main import create_app
from cekrir.middleware import RequirePermission
from cekrir.routers.detections import device_router
from cekrir.routers.locations import router as location_router
from cekrir.routers.midtrans import router as midtrans_router
from cekrir.schemas import CameraFrameResult, ShipmentRead
from cekrir.services import devices, location_management, midtrans
from cekrir.services.barcodes import decode_frame
from cekrir.validation.device_auth import registered_esp


def test_esp_lookup_requires_registered_id_but_no_key():
    location_id = uuid4()
    session = Mock()
    session.get.return_value = EspDevice(device_id="esp-1", location_id=location_id)
    assert registered_esp("esp-1", session) == ("esp-1", location_id)
    assert session.get.return_value.last_seen_at is not None
    session.get.return_value = None
    with pytest.raises(HTTPException) as exc:
        registered_esp("unknown", session)
    assert exc.value.status_code == 404


def test_barcode_decoder_handles_jpeg_and_uses_grayscale_and_enhancement():
    code = zxingcpp.create_barcode("CEKRIR123456", zxingcpp.BarcodeFormat.Code128)
    image = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3)).convert("RGB")
    output = BytesIO()
    image.save(output, format="JPEG", quality=80)
    real_read = zxingcpp.read_barcodes
    modes = []

    def read(frame, **kwargs):
        modes.append(frame.mode)
        return real_read(frame, **kwargs)

    with patch("cekrir.services.barcodes.zxingcpp.read_barcodes", side_effect=read):
        assert decode_frame(output.getvalue()) == ["CEKRIR123456"]
    assert modes == ["L", "L"]


def test_barcode_decoder_recovers_multiple_codes_when_full_frame_scan_misses():
    image = Image.new("L", (1600, 1200), "white")
    for number, position in (("11004708501238", (550, 100)), ("11004708501239", (550, 800))):
        code = zxingcpp.create_barcode(number, zxingcpp.BarcodeFormat.Code128)
        barcode = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3)).convert("L")
        image.paste(barcode, position)
    output = BytesIO()
    image.save(output, format="JPEG", quality=85)
    real_read = zxingcpp.read_barcodes

    def miss_full_frame(frame, **kwargs):
        return [] if frame.size == image.size else real_read(frame, **kwargs)

    with patch("cekrir.services.barcodes.zxingcpp.read_barcodes", side_effect=miss_full_frame):
        assert set(decode_frame(output.getvalue())) == {"11004708501238", "11004708501239"}


def test_midtrans_request_uses_server_key_and_sandbox_no_redirects():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    response = httpx.Response(200, json={})
    with patch("cekrir.services.midtrans.httpx.request", return_value=response) as request:
        midtrans._request(settings, "POST", "/v2/charge", payload={"a": 1})
    args, kwargs = request.call_args
    assert args == ("POST", "https://api.sandbox.midtrans.com/v2/charge")
    assert kwargs["auth"] == ("sandbox-key", "")
    assert kwargs["follow_redirects"] is False


def test_midtrans_rejection_identifies_invalid_credentials_without_leaking_key():
    settings = Settings(_env_file=None, midtrans_server_key="private-test-key")
    with (
        patch("cekrir.services.midtrans.httpx.request", return_value=httpx.Response(401)),
        pytest.raises(midtrans.MidtransError, match="authentication failed.*401") as exc,
    ):
        midtrans._request(settings, "POST", "/v2/charge", payload={})
    assert "private-test-key" not in str(exc.value)


def test_midtrans_ownership_and_qr_url_are_restricted():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id, other_id, transaction_id = uuid4(), uuid4(), uuid4()
    row = Payment(
        order_id="ORDER1",
        user_id=user_id,
        amount=10000,
        environment="sandbox",
        transaction_id=str(transaction_id),
        midtrans_border_qr_url="https://api.sandbox.midtrans.com/v4/qris/A12025ExampleID/qr-code",
        status="pending",
    )
    session = Mock()
    session.scalar.return_value = row
    with pytest.raises(midtrans.MidtransNotFound):
        midtrans.qr(session, other_id, settings, "ORDER1", "bordered")
    png = b"\x89PNG\r\n\x1a\nexample"
    with patch(
        "cekrir.services.midtrans._request", return_value=httpx.Response(200, content=png)
    ) as send:
        assert midtrans.qr(session, user_id, settings, "ORDER1", "bordered") == png
    assert send.call_args.args[2] == "/v4/qris/A12025ExampleID/qr-code"


def test_midtrans_saves_only_trusted_bordered_qr_action():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id = uuid4()
    row = Payment(order_id="ORDER1", user_id=user_id, amount=10000, environment="sandbox")
    data = {
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "pending", "gross_amount": "10000.00",
        "actions": [
            {"name": "generate-qr-code", "method": "GET", "url": "https://example.com/qr"},
            {"name": "generate-qr-code-v2", "method": "GET",
             "url": "https://merchants-app.sbx.midtrans.com/v4/qris/gopay/A12025ExampleID/qr-code"},
        ],
    }
    session = Mock()
    midtrans._update(session, row, httpx.Response(201, json=data))
    url = "https://merchants-app.sbx.midtrans.com/v4/qris/gopay/A12025ExampleID/qr-code"
    assert row.midtrans_border_qr_url == url
    session.scalar.return_value = row
    with patch("cekrir.services.midtrans.httpx.get", return_value=httpx.Response(
        200, content=b"\x89PNG\r\n\x1a\noriginal", request=httpx.Request("GET", url)
    )) as request:
        assert midtrans.qr(session, user_id, settings, "ORDER1", "bordered").endswith(b"original")
    assert request.call_args.args[0] == url
    assert "auth" not in request.call_args.kwargs
    data["actions"][1]["url"] = "https://attacker.example/v4/qris/A12025ExampleID/qr-code"
    row.midtrans_border_qr_url = None
    row.transaction_id = None
    midtrans._update(session, row, httpx.Response(200, json=data))
    assert row.midtrans_border_qr_url is None
    row.transaction_id = None
    with pytest.raises(midtrans.MidtransConflict, match="Requested QR URL unavailable"):
        midtrans.qr(session, user_id, settings, "ORDER1", "bordered")


def test_midtrans_saves_both_qr_urls_and_falls_back_only_when_requested():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id, transaction_id = uuid4(), str(uuid4())
    row = Payment(order_id="ORDER1", user_id=user_id, amount=10000, environment="sandbox")
    standard = f"https://api.sandbox.midtrans.com/v2/qris/{transaction_id}/qr-code"
    bordered = "https://merchants-app.sbx.midtrans.com/v4/qris/gopay/A12025ExampleID/qr-code"
    data = {
        "order_id": "ORDER1", "transaction_id": transaction_id,
        "transaction_status": "pending", "gross_amount": "10000.00",
        "actions": [
            {"name": "generate-qr-code", "method": "GET", "url": standard},
            {"name": "generate-qr-code-v2", "method": "GET", "url": bordered},
        ],
    }
    session = Mock()
    midtrans._update(session, row, httpx.Response(201, json=data))
    assert row.midtrans_standard_qr_url == standard
    assert row.midtrans_border_qr_url == bordered
    session.scalar.return_value = row
    png = b"\x89PNG\r\n\x1a\nstandard"
    with (
        patch("cekrir.services.midtrans.httpx.get", side_effect=httpx.ConnectError("offline")),
        patch(
            "cekrir.services.midtrans._request", return_value=httpx.Response(200, content=png)
        ) as get,
    ):
        assert midtrans.qr(session, user_id, settings, "ORDER1", "bordered") == png
        assert get.call_args.args[2] == f"/v2/qris/{transaction_id}/qr-code"
        assert midtrans.qr(session, user_id, settings, "ORDER1", "standard") == png


def test_midtrans_qr_endpoint_returns_original_png_bytes():
    app = FastAPI()
    app.include_router(midtrans_router)
    app.state.settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    app.dependency_overrides[get_session] = lambda: Mock()
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    for route in midtrans_router.routes:
        for dep in route.dependencies:
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    png = b"\x89PNG\r\n\x1a\noriginal-provider-image"
    with patch("cekrir.services.midtrans.qr", return_value=png) as get_qr:
        assert TestClient(app).get("/api/v1/midtrans/transactions/ORDER1/qr").status_code == 404
        for suffix, variant in (("/qr/bordered", "bordered"), ("/qr/standard", "standard")):
            response = TestClient(app).get(f"/api/v1/midtrans/transactions/ORDER1{suffix}")
            assert response.status_code == 200
            assert response.headers["content-type"] == "image/png"
            assert response.content == png
            if variant:
                assert get_qr.call_args.args[-1] == variant


def test_midtrans_creation_reserves_order_and_does_not_retry_charge():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id, transaction_id = uuid4(), uuid4()
    row = Payment(
        order_id="ORDER1", user_id=user_id, amount=10000, environment="sandbox", status="creating"
    )
    session = Mock()
    session.scalar.side_effect = ["ORDER1", row]
    body = {
        "order_id": "ORDER1",
        "transaction_id": str(transaction_id),
        "transaction_status": "pending",
        "gross_amount": "10000.00",
    }
    with patch(
        "cekrir.services.midtrans._request", return_value=httpx.Response(201, json=body)
    ) as send:
        assert midtrans.create(session, user_id, settings, "ORDER1", 10000).status == "pending"
        assert send.call_count == 1
    session.scalar.side_effect = None
    session.scalar.return_value = None
    with (
        patch("cekrir.services.midtrans._request") as send,
        pytest.raises(midtrans.MidtransConflict),
    ):
        midtrans.create(session, user_id, settings, "ORDER1", 10000)
    send.assert_not_called()


def test_midtrans_status_and_cancel_refresh_only_owned_order():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    owner = uuid4()
    row = Payment(
        order_id="ORDER1", user_id=owner, amount=10000, environment="sandbox", status="creating"
    )
    session = Mock()
    session.scalar.return_value = row
    data = {
        "order_id": "ORDER1",
        "transaction_id": str(uuid4()),
        "transaction_status": "pending",
        "gross_amount": "10000.00",
    }
    with patch(
        "cekrir.services.midtrans._request", return_value=httpx.Response(200, json=data)
    ) as send:
        assert midtrans.status(session, owner, settings, "ORDER1").status == "pending"
        assert send.call_args.args[2] == "/v2/ORDER1/status"
        data["transaction_status"] = "cancel"
        send.return_value = httpx.Response(200, json=data)
        cancelled = midtrans.cancel(session, owner, settings, "ORDER1")
        assert cancelled.status == "settlement"
        assert cancelled.midtrans_status == "cancel"
        assert cancelled.simulated_settlement is True
        assert send.call_args.args[2] == "/v2/ORDER1/cancel"
        assert midtrans.status(session, owner, settings, "ORDER1").status == "settlement"
        with pytest.raises(midtrans.MidtransNotFound):
            midtrans.cancel(session, uuid4(), settings, "ORDER1")
        assert send.call_count == 3


def test_production_cancellation_stays_cancelled():
    settings = Settings(
        _env_file=None, midtrans_server_key="test-key", midtrans_environment="production"
    )
    owner = uuid4()
    row = Payment(order_id="ORDER1", user_id=owner, amount=10000, environment="production")
    session = Mock()
    session.scalar.return_value = row
    data = {
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "cancel", "gross_amount": "10000.00",
    }
    with patch("cekrir.services.midtrans._request", return_value=httpx.Response(200, json=data)):
        result = midtrans.cancel(session, owner, settings, "ORDER1")
    assert result.status == result.midtrans_status == "cancel"
    assert not result.simulated_settlement


def test_sandbox_cancel_does_not_simulate_without_provider_confirmation():
    settings = Settings(_env_file=None, midtrans_server_key="test-key")
    owner = uuid4()
    row = Payment(order_id="ORDER1", user_id=owner, amount=10000, environment="sandbox")
    session = Mock()
    session.scalar.return_value = row
    data = {
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "pending", "gross_amount": "10000.00",
    }
    with (
        patch("cekrir.services.midtrans._request", return_value=httpx.Response(200, json=data)),
        pytest.raises(midtrans.MidtransConflict, match="did not confirm cancellation"),
    ):
        midtrans.cancel(session, owner, settings, "ORDER1")
    assert not row.simulated_settlement


def test_sandbox_simulated_settlement_marks_linked_installation_paid():
    settings = Settings(_env_file=None, midtrans_server_key="test-key")
    owner = uuid4()
    row = Payment(
        order_id="ORDER1", user_id=owner, amount=10000, environment="sandbox",
        installation_order_id=uuid4(),
    )
    order = Mock(status="pending")
    session = Mock()
    session.scalar.side_effect = [row, order]
    data = {
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "cancel", "gross_amount": "10000.00",
    }
    with patch("cekrir.services.midtrans._request", return_value=httpx.Response(200, json=data)):
        result = midtrans.cancel(session, owner, settings, "ORDER1")
    assert result.status == "settlement"
    assert result.midtrans_status == "cancel"
    assert result.simulated_settlement is True
    assert order.status == "paid"


def test_midtrans_installation_payment_validates_owner_and_amount():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id, installation_id = uuid4(), uuid4()
    session = Mock()
    session.execute.return_value.one_or_none.return_value = None
    with pytest.raises(midtrans.MidtransNotFound):
        midtrans.create(session, user_id, settings, "ORDER1", 10000, installation_id)

    order = Mock(status="pending")
    session.execute.return_value.one_or_none.return_value = (order, 20000, "IDR")
    with pytest.raises(midtrans.MidtransConflict, match="amount"):
        midtrans.create(session, user_id, settings, "ORDER1", 10000, installation_id)

    session.execute.return_value.one_or_none.return_value = (order, 10000, "IDR")
    session.scalar.return_value = uuid4()
    with pytest.raises(midtrans.MidtransConflict, match="active payment"):
        midtrans.create(session, user_id, settings, "ORDER1", 10000, installation_id)


def test_midtrans_charge_links_valid_installation_order():
    settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    user_id, installation_id = uuid4(), uuid4()
    session = Mock()
    session.execute.return_value.one_or_none.return_value = (Mock(status="pending"), 10000, "IDR")
    row = Payment(
        order_id="ORDER1", user_id=user_id, amount=10000, environment="sandbox",
        status="creating", installation_order_id=installation_id,
    )
    session.scalar.side_effect = [None, "ORDER1", row]
    response = httpx.Response(201, json={
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "pending", "gross_amount": "10000.00",
    })
    with patch("cekrir.services.midtrans._request", return_value=response) as request:
        result = midtrans.create(session, user_id, settings, "ORDER1", 10000, installation_id)
    assert result.installation_order_id == installation_id
    assert result.status == "pending"
    assert request.call_args.kwargs["payload"]["transaction_details"]["gross_amount"] == 10000


def test_midtrans_settlement_marks_linked_pending_installation_paid():
    user_id, installation_id = uuid4(), uuid4()
    row = Payment(
        order_id="ORDER1", user_id=user_id, amount=10000, environment="sandbox",
        status="pending", installation_order_id=installation_id,
    )
    order = Mock(status="pending")
    session = Mock()
    session.scalar.return_value = order
    response = httpx.Response(200, json={
        "order_id": "ORDER1", "transaction_id": str(uuid4()),
        "transaction_status": "settlement", "gross_amount": "10000.00",
    })
    assert midtrans._update(session, row, response).status == "settlement"
    assert order.status == "paid"
    session.commit.assert_called_once()


def test_esp_frame_route_passes_registered_id_and_jpeg_to_ingestion():
    app = FastAPI()
    app.include_router(device_router)
    app.state.settings = Settings(
        _env_file=None, environment="staging", staging_allow_unauthenticated_esp=True
    )
    location_id = uuid4()
    session = Mock()
    session.get.return_value = EspDevice(device_id="esp-1", location_id=location_id)
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_provider] = lambda: Mock()
    app.dependency_overrides[get_publisher] = lambda: Mock()
    app.dependency_overrides[get_detection_settings] = lambda: app.state.settings
    with patch(
        "cekrir.services.detections.ingest_esp_frame", return_value=CameraFrameResult()
    ) as ingest:
        result = TestClient(app).post(
            "/api/v1/devices/esp-1/frames", content=b"jpeg", headers={"Content-Type": "image/jpeg"}
        )
    assert result.status_code == 200
    assert ingest.call_args.args[:2] == (b"jpeg", "esp-1")
    assert ingest.call_args.kwargs["location_id"] == location_id


def test_main_app_allows_registered_esp_frame_without_credentials():
    app = create_app(settings=Settings(_env_file=None), engine=Mock())
    session = Mock()
    session.get.return_value = EspDevice(device_id="esp-1", location_id=uuid4())
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_provider] = lambda: Mock()
    app.dependency_overrides[get_publisher] = lambda: Mock()
    with patch("cekrir.services.detections.ingest_esp_frame", return_value=CameraFrameResult()):
        response = TestClient(app).post(
            "/api/v1/devices/esp-1/frames",
            content=b"jpeg",
            headers={"Content-Type": "image/jpeg"},
        )
    assert response.status_code == 200


def test_staging_esp_route_decodes_a_real_barcode_without_a_courier():
    app = FastAPI()
    app.include_router(device_router)
    app.state.settings = Settings(
        _env_file=None, environment="staging", staging_allow_unauthenticated_esp=True
    )
    session = Mock()
    session.get.return_value = EspDevice(device_id="esp-1", location_id=uuid4())
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_provider] = lambda: Mock()
    app.dependency_overrides[get_publisher] = lambda: Mock()
    app.dependency_overrides[get_detection_settings] = lambda: app.state.settings
    code = zxingcpp.create_barcode("CEKRIR123456", zxingcpp.BarcodeFormat.Code128)
    picture = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3))
    jpeg = BytesIO()
    picture.save(jpeg, format="JPEG", quality=85)
    shipment_id = uuid4()
    saved = ShipmentRead(
        id=shipment_id, resi_number="CEKRIR123456", courier=None, source="camera",
        camera_id="esp-1", provider="device", status="delivered", summary="Detected",
        created_at="2026-01-01T00:00:00Z", checked_at="2026-01-01T00:00:00Z",
        last_detected_at=None, photo_status="not_requested", photo_captured_at=None,
    )
    with (
        patch(
            "cekrir.services.detections.register_shipment", return_value=(saved, True, None)
        ) as register,
        patch("cekrir.routers.detections.schedule_photo"),
    ):
        result = TestClient(app).post(
            "/api/v1/devices/esp-1/frames",
            content=jpeg.getvalue(),
            headers={"Content-Type": "image/jpeg"},
        )
    assert result.status_code == 200
    assert result.json()["detections"][0]["resi_number"] == "CEKRIR123456"
    assert result.json()["detections"][0]["shipment_id"] == str(shipment_id)
    assert result.json()["detections"][0]["created"] is True
    assert register.call_args.args[1].courier is None
    assert register.call_args.kwargs["location_id"] == session.get.return_value.location_id
    assert result.json()["detections"][0]["location_id"] == str(
        session.get.return_value.location_id
    )


def test_midtrans_router_routes_and_enforces_input_and_permissions():
    app = FastAPI()
    app.include_router(midtrans_router)
    app.state.settings = Settings(_env_file=None, midtrans_server_key="sandbox-key")
    app.dependency_overrides[get_session] = lambda: Mock()
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    client = TestClient(app)
    assert client.get("/api/v1/midtrans/transactions").status_code == 401
    for route in midtrans_router.routes:
        for dep in route.dependencies:
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    assert (
        client.post(
            "/api/v1/midtrans/transactions", json={"order_id": "../x", "gross_amount": 1}
        ).status_code
        == 422
    )
    with patch("cekrir.services.midtrans.list_transactions", return_value=[]):
        assert client.get("/api/v1/midtrans/transactions").json() == []


def test_location_esp_endpoint_returns_device_and_requires_location_access():
    app = FastAPI()
    app.include_router(location_router)
    app.dependency_overrides[get_session] = lambda: Mock()
    app.dependency_overrides[get_user_id] = lambda: uuid4()
    for route in location_router.routes:
        for dep in getattr(route, "dependencies", []):
            if isinstance(dep.dependency, RequirePermission):
                app.dependency_overrides[dep.dependency] = lambda: None
    location_id = uuid4()
    row = EspDevice(device_id="esp-1", location_id=location_id)
    with patch("cekrir.services.devices.get_location_esp", return_value=row):
        response = TestClient(app).get(f"/api/v1/locations/{location_id}/esp")
    assert response.status_code == 200
    assert response.json()["device_id"] == "esp-1"
    with patch(
        "cekrir.services.devices._owned_location",
        side_effect=location_management.LocationResourceNotFound,
    ):
        with pytest.raises(location_management.LocationResourceNotFound):
            devices.get_location_esp(Mock(), uuid4(), location_id)
