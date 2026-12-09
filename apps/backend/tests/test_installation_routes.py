from hashlib import sha512
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from pydantic import SecretStr

from cekrir.db.model import InstallationOrder
from cekrir.services.installation import _address_cipher


def test_order_payment_and_verified_settlement(client, database_url):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "seed-admin@example.test", "password": "isolated-test-admin-password"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    location_id = login.json()["location_id"]
    path = f"/api/v1/locations/{location_id}/installation"
    address = {
        "recipient_name": "Test",
        "phone": "+62812345678",
        "street_address": "Street 1",
        "city": "Bandung",
        "province": "Jawa Barat",
        "postal_code": "40123",
    }
    order_headers = {**headers, "Idempotency-Key": f"order-{uuid4()}"}
    created = client.post(f"{path}/orders", headers=order_headers, json={"address": address})
    assert created.status_code == 201
    order = created.json()
    assert order["amount"] == 100000
    assert (
        client.post(f"{path}/orders", headers=order_headers, json={"address": address}).json()
        == order
    )
    assert (
        client.post(
            f"{path}/orders",
            headers=order_headers,
            json={"address": {**address, "city": "Jakarta"}},
        ).status_code
        == 409
    )
    with client.app.state.session_factory() as session:
        saved = session.get(InstallationOrder, UUID(order["id"]))
        assert b"Street 1" not in saved.address_ciphertext
        assert b"Street 1" in _address_cipher(client.app.state.settings).decrypt(
            saved.address_ciphertext
        )
    client.app.state.settings.midtrans_server_key = SecretStr("sandbox-test-key")
    tx_id = str(uuid4())
    transaction = {}

    def midtrans_request(settings, method, request_path, *, payload=None):
        if method == "POST":
            transaction.update(
                {
                    "order_id": payload["transaction_details"]["order_id"],
                    "gross_amount": "100000.00",
                    "transaction_id": tx_id,
                    "transaction_status": "pending",
                }
            )
        return httpx.Response(200, json=transaction)

    with patch("cekrir.services.midtrans._request", side_effect=midtrans_request) as send:
        payment_url = f"{path}/orders/{order['id']}/payment"
        payment = client.post(payment_url, headers=headers)
        assert payment.status_code == 200
        assert payment.json()["installation_order_id"] == order["id"]
        assert client.post(payment_url, headers=headers).json()["id"] == payment.json()["id"]
        assert send.call_count == 1
        assert client.get(f"{path}/orders/current", headers=headers).json()["qris"] == {
            "order_id": payment.json()["order_id"],
            "environment": "sandbox",
            "status": "pending",
        }
        signature = sha512(
            (transaction["order_id"] + "200" + "100000.00" + "sandbox-test-key").encode()
        ).hexdigest()
        notice = {
            "order_id": transaction["order_id"],
            "status_code": "200",
            "gross_amount": "100000.00",
            "signature_key": signature,
        }
        transaction["transaction_status"] = "settlement"
        callback = "/api/v1/midtrans/transactions/notifications"
        assert client.post(callback, json={**notice, "signature_key": "0" * 128}).status_code == 401
        assert client.post(callback, json=notice).status_code == 200
        assert client.post(callback, json=notice).status_code == 200
        assert (
            client.get(f"{path}/orders/{order['id']}", headers=headers).json()["status"] == "paid"
        )
        assert (
            client.get(f"{path}/orders/{order['id']}", headers=headers).json()["qris"]["status"]
            == "settlement"
        )


def test_legacy_frontend_quote_creates_order_and_starts_payment(client, database_url):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "seed-admin@example.test", "password": "isolated-test-admin-password"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    location = client.post(
        "/api/v1/locations", headers=headers, json={"name": "Frontend compatibility"}
    ).json()["id"]
    path = f"/api/v1/locations/{location}/installation"
    address = {
        "recipient_name": "Test",
        "phone": "+62812345678",
        "street_address": "Street 1",
        "city": "Bandung",
        "province": "Jawa Barat",
        "postal_code": "40123",
    }
    quote = client.post(f"{path}/quotes", headers=headers, json={"address": address})
    assert quote.status_code == 200
    quote_data = quote.json()
    assert quote_data["amount"] == 100000
    assert (
        client.post(f"{path}/quotes", headers=headers, json={"address": address}).json()["id"]
        == quote_data["id"]
    )
    with client.app.state.session_factory() as session:
        assert session.get(InstallationOrder, UUID(quote_data["id"])) is not None
    client.app.state.settings.midtrans_server_key = SecretStr("sandbox-test-key")
    tx_id = str(uuid4())
    qr = "https://merchants-app.sbx.midtrans.com/v4/qris/gopay/example/qr-code"

    def midtrans_request(settings, method, request_path, *, payload=None):
        return httpx.Response(
            200,
            json={
                "order_id": payload["transaction_details"]["order_id"],
                "gross_amount": "100000.00",
                "transaction_id": tx_id,
                "transaction_status": "pending",
                "actions": [{"name": "generate-qr-code-v2", "method": "GET", "url": qr}],
            },
        )

    with patch("cekrir.services.midtrans._request", side_effect=midtrans_request) as send:
        order_headers = {**headers, "Idempotency-Key": f"frontend-{uuid4()}"}
        result = client.post(
            f"{path}/orders", headers=order_headers, json={"quote_id": quote_data["id"]}
        )
        assert result.status_code == 201
        assert result.json()["id"] == quote_data["id"]
        assert result.json()["checkout_url"] == qr
        assert result.json()["qris"]["status"] == "pending"
        assert (
            client.post(
                f"{path}/orders", headers=order_headers, json={"quote_id": quote_data["id"]}
            ).json()
            == result.json()
        )
        assert client.get(f"{path}/orders/current", headers=headers).json() == result.json()
        assert send.call_count == 1
