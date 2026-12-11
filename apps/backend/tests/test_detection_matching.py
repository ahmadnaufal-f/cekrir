from unittest.mock import Mock
from uuid import uuid4

import pytest

from cekrir.db.repository import AmbiguousShipmentDetection, ShipmentRepository
from cekrir.validation.shipments import DetectionInput


def test_courierless_detection_matches_unique_shipment_at_location():
    session = Mock()
    shipment = Mock()
    session.scalars.return_value.all.return_value = [shipment]
    location_id = uuid4()

    result = ShipmentRepository(session).find_shipment(
        DetectionInput(resi_number="abc123", camera_id="camera"), location_id
    )

    assert result is shipment
    query = session.scalars.call_args.args[0]
    params = query.compile().params
    assert "ABC123" in params.values()
    assert location_id in params.values()
    assert "shipment.courier" not in str(query.whereclause)


def test_courierless_detection_rejects_ambiguous_matches():
    session = Mock()
    session.scalars.return_value.all.return_value = [Mock(), Mock()]

    with pytest.raises(AmbiguousShipmentDetection):
        ShipmentRepository(session).find_shipment(
            DetectionInput(resi_number="abc123", camera_id="camera"), uuid4()
        )


def test_courier_supplied_still_matches_exactly():
    session = Mock()
    shipment = Mock()
    session.scalar.return_value = shipment

    assert ShipmentRepository(session).find_shipment(
        DetectionInput(resi_number="abc123", camera_id="camera", courier="jne"), uuid4()
    ) is shipment
    query = session.scalar.call_args.args[0]
    assert "jne" in query.compile().params.values()
