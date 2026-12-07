from unittest.mock import patch
from uuid import uuid4

import httpx
from pydantic import SecretStr
from sqlalchemy import delete, select

from cekrir.db.model import Payment


def test_midtrans_charge_creates_payment_and_refreshes_it(client):
    client.app.state.settings.midtrans_server_key = SecretStr("sandbox-test-key")
    client.app.state.settings.midtrans_environment = "sandbox"
    transaction_id = str(uuid4())
    result = {
        "order_id": f"qris-{uuid4().hex}",
        "transaction_id": transaction_id,
        "transaction_status": "pending",
        "gross_amount": "10000.00",
    }
    with patch(
        "cekrir.services.midtrans.httpx.request", return_value=httpx.Response(201, json=result)
    ) as send:
        response = client.post(
            "/api/v1/midtrans/transactions",
            json={"order_id": result["order_id"], "gross_amount": 10000},
        )
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    assert send.call_args.args == ("POST", "https://api.sandbox.midtrans.com/v2/charge")
    assert send.call_args.kwargs["json"]["payment_type"] == "qris"
    with client.app.state.session_factory() as session:
        row = session.scalar(select(Payment).where(Payment.order_id == result["order_id"]))
        assert row is not None
        assert str(row.id) == response.json()["id"]
        assert row.reference == result["order_id"]
        assert row.transaction_id == transaction_id
        assert row.status == "pending"
        session.execute(delete(Payment).where(Payment.id == row.id))
        session.commit()
