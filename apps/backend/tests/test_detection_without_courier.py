from io import BytesIO

import zxingcpp
from PIL import Image
from sqlalchemy import select

from cekrir.db.model import Shipment


def test_frame_without_courier_creates_and_deduplicates_shipment(client):
    code = zxingcpp.create_barcode("11004708501238", zxingcpp.BarcodeFormat.Code128)
    image = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3))
    jpeg = BytesIO()
    image.save(jpeg, format="JPEG", quality=85)
    url = "/api/v1/detections/frame?camera_id=esp-test"
    headers = {"Content-Type": "image/jpeg", "X-Ingest-Key": "test-key"}
    first = client.post(url, content=jpeg.getvalue(), headers=headers)
    second = client.post(url, content=jpeg.getvalue(), headers=headers)

    assert first.status_code == second.status_code == 200
    first_detection = first.json()["detections"][0]
    second_detection = second.json()["detections"][0]
    assert first_detection["created"] is True
    assert second_detection["created"] is False
    assert second_detection["shipment_id"] == first_detection["shipment_id"]
    with client.app.state.session_factory() as session:
        shipments = session.scalars(
            select(Shipment).where(Shipment.resi_number == "11004708501238")
        ).all()
        assert len(shipments) == 1
        assert shipments[0].courier is None
