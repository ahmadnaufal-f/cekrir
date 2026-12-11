from io import BytesIO
from unittest.mock import Mock
from uuid import uuid4

import zxingcpp
from PIL import Image
from sqlalchemy import delete, select

from cekrir.db.model import (
    EspDevice,
    Location,
    Notification,
    Role,
    Shipment,
    ShipmentSource,
    ShipmentStatus,
    User,
)
from cekrir.db.repository import ShipmentRepository
from cekrir.dependencies import get_publisher
from cekrir.validation.shipments import ExpectedPackageInput


def test_esp_shipments_are_scoped_to_registered_location(client):
    client.app.dependency_overrides[get_publisher] = lambda: Mock()
    ids = [uuid4(), uuid4()]
    devices = [f"test-{uuid4()}", f"test-{uuid4()}"]
    with client.app.state.session_factory.begin() as session:
        admin = session.scalar(select(User).join(Role).where(Role.code == "admin").limit(1))
        assert admin is not None
        for location_id, device_id in zip(ids, devices, strict=True):
            session.add(Location(
                id=location_id, name="ESP location test", admin_user_id=admin.id,
                admin_role_id=admin.role_id, admin_role_code="admin",
            ))
            session.flush()
            session.add(EspDevice(device_id=device_id, location_id=location_id))
        expected, _ = ShipmentRepository(session).add_expected(
            ExpectedPackageInput(resi_number="EXPECTED123", courier="spx"), ids[0]
        )
        expected_id = expected.id
        other_expected, _ = ShipmentRepository(session).add_expected(
            ExpectedPackageInput(resi_number="EXPECTED123", courier="spx"), ids[1]
        )
        other_expected_id = other_expected.id
        for courier in ("spx", "jne"):
            session.add(Shipment(
                location_id=ids[0], courier=courier, resi_number="AMBIGUOUS123",
                source=ShipmentSource.MANUAL, status=ShipmentStatus.PENDING,
                summary="Waiting", provider="manual",
            ))

    def frame(number):
        code = zxingcpp.create_barcode(number, zxingcpp.BarcodeFormat.Code128)
        image = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3))
        data = BytesIO()
        image.save(data, format="JPEG", quality=90)
        return data.getvalue()

    def send(device, body, query=""):
        return client.post(
            f"/api/v1/devices/{device}/frames{query}", content=body,
            headers={"Content-Type": "image/jpeg"},
        )

    try:
        body = frame("LOCATION12345")
        first = send(devices[0], body)
        repeat = send(devices[0], body)
        other = send(devices[1], body)
        for response in (first, repeat, other):
            assert response.status_code == 200
        a, b, c = [r.json()["detections"][0] for r in (first, repeat, other)]
        assert a["location_id"] == b["location_id"] == str(ids[0])
        assert c["location_id"] == str(ids[1])
        assert a["created"] is True and b["created"] is False and c["created"] is True
        assert a["shipment_id"] == b["shipment_id"] != c["shipment_id"]
        matched = send(devices[0], frame("EXPECTED123"))
        assert matched.status_code == 200
        assert matched.json()["detections"][0]["shipment_id"] == str(expected_id)
        assert matched.json()["detections"][0]["created"] is False
        repeated = send(devices[0], frame("EXPECTED123"))
        assert repeated.json()["detections"][0]["shipment_id"] == str(expected_id)
        assert repeated.json()["detections"][0]["created"] is False
        ambiguous = send(devices[0], frame("AMBIGUOUS123"))
        assert ambiguous.status_code == 409
        assert "specify the courier" in ambiguous.json()["detail"]
        specified = send(devices[0], frame("AMBIGUOUS123"), "?courier=spx")
        assert specified.status_code == 200
        assert specified.json()["detections"][0]["created"] is False
        with client.app.state.session_factory() as session:
            rows = session.scalars(
                select(Shipment).where(Shipment.resi_number == "LOCATION12345")
            ).all()
            assert {row.location_id for row in rows} == set(ids)
            assert all(row.location_id is not None for row in rows)
            events = session.scalars(
                select(Notification).where(Notification.shipment_id.in_([row.id for row in rows]))
            ).all()
            assert {event.location_id for event in events} == set(ids)
            expected_row = session.get(Shipment, expected_id)
            assert expected_row.location_id == ids[0]
            assert expected_row.courier == "spx"
            assert expected_row.status.value == "delivered"
            assert expected_row.last_detected_at is not None
            assert session.get(Shipment, other_expected_id).status == ShipmentStatus.PENDING
            ambiguous_rows = session.scalars(select(Shipment).where(
                Shipment.resi_number == "AMBIGUOUS123", Shipment.location_id == ids[0]
            )).all()
            assert len(ambiguous_rows) == 2
            assert {row.courier: row.status for row in ambiguous_rows} == {
                "spx": ShipmentStatus.DELIVERED, "jne": ShipmentStatus.PENDING,
            }
            assert len(session.scalars(select(Shipment).where(
                Shipment.resi_number == "EXPECTED123", Shipment.location_id == ids[0]
            )).all()) == 1
            assert len(session.scalars(select(Notification).where(
                Notification.shipment_id == expected_id
            )).all()) == 1
    finally:
        with client.app.state.session_factory.begin() as session:
            session.execute(delete(Location).where(Location.id.in_(ids)))
