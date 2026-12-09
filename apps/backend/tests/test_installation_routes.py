from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import InstallationOrder, InstallationQuote, Location, Payment, Role, User
from cekrir.db.session import get_session
from cekrir.main import create_app


def test_installation_routes_are_owner_scoped_and_checkout_fails_closed(
    test_database_url, monkeypatch
):
    url = test_database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url)
    with engine.connect() as connection:
        outer = connection.begin()
        try:
            session = Session(bind=connection)
            admin_role = session.scalar(select(Role).where(Role.code == "admin"))
            member_role = session.scalar(select(Role).where(Role.code == "member"))
            now = datetime.now(UTC)
            admin = User(
                id=uuid4(),
                email=f"{uuid4()}@example.test",
                full_name="Admin",
                password_hash="x",
                role_record=admin_role,
                is_active=True,
                email_verified_at=now,
            )
            other = User(
                id=uuid4(),
                email=f"{uuid4()}@example.test",
                full_name="Other",
                password_hash="x",
                role_record=admin_role,
                is_active=True,
                email_verified_at=now,
            )
            member = User(
                id=uuid4(),
                email=f"{uuid4()}@example.test",
                full_name="Member",
                password_hash="x",
                role_record=member_role,
                is_active=True,
                email_verified_at=now,
            )
            session.add_all([admin, other, member])
            session.flush()
            location = Location(id=uuid4(), name="Test", admin=admin)
            other_location = Location(id=uuid4(), name="Other", admin=other)
            session.add_all([location, other_location])
            session.flush()

            principals = {
                "admin": {"id": str(admin.id), "permissions": {"locations:manage"}},
                "other": {"id": str(other.id), "permissions": {"locations:manage"}},
                "member": {"id": str(member.id), "permissions": set()},
                # A role check is still required even if permissions are misconfigured.
                "member-permission": {"id": str(member.id), "permissions": {"locations:manage"}},
            }
            monkeypatch.setattr(
                "cekrir.middleware.role_permissions.authenticate_token",
                lambda token, *_: principals.get(token),
            )
            app = create_app(settings=Settings(_env_file=None, DATABASE_URL=test_database_url))
            app.dependency_overrides[get_session] = lambda: session
            client = TestClient(app)
            path = f"/api/v1/locations/{location.id}/installation"
            headers = {"Authorization": "Bearer admin"}
            address = {
                "recipient_name": "Test",
                "phone": "+62812345678",
                "street_address": "Street 1",
                "city": "Bandung",
                "province": "Jawa Barat",
                "postal_code": "40123",
            }

            assert client.get(f"{path}/orders/current").status_code == 401
            assert (
                client.get(
                    f"{path}/orders/current", headers={"Authorization": "Bearer member"}
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"{path}/orders/current", headers={"Authorization": "Bearer member-permission"}
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"{path}/orders/current", headers={"Authorization": "Bearer other"}
                ).status_code
                == 404
            )
            assert client.get(f"{path}/orders/current", headers=headers).json() is None
            assert (
                client.post(
                    f"{path}/quotes", headers=headers, json={"address": address}
                ).status_code
                == 503
            )
            assert (
                client.post(
                    f"{path}/quotes",
                    headers=headers,
                    json={"address": {**address, "postal_code": "bad"}},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    f"{path}/orders", headers=headers, json={"quote_id": str(uuid4())}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    f"{path}/orders",
                    headers={**headers, "Idempotency-Key": "retry-1"},
                    json={"quote_id": str(uuid4())},
                ).status_code
                == 503
            )
            assert session.scalar(select(InstallationQuote.id)) is None
            assert session.scalar(select(InstallationOrder.id)) is None

            quote = InstallationQuote(
                id=uuid4(),
                location_id=location.id,
                admin_user_id=admin.id,
                address_ciphertext=b"fake-ciphertext",
                address_key_id="test",
                product_code="test",
                pricing_version="test",
                amount=100000,
                expires_at=now + timedelta(hours=1),
            )
            session.add(quote)
            session.flush()
            order = InstallationOrder(
                id=uuid4(),
                quote_id=quote.id,
                location_id=location.id,
                admin_user_id=admin.id,
                idempotency_key="key",
                provider_reference="private-reference",
            )
            session.add(order)
            session.flush()
            expected = {
                "id": str(order.id),
                "amount": 100000,
                "currency": "IDR",
                "status": "pending",
                "checkout_url": None,
                "qris": None,
            }
            assert client.get(f"{path}/orders/current", headers=headers).json() == expected
            assert client.get(f"{path}/orders/{order.id}", headers=headers).json() == expected

            payment = Payment(
                user_id=admin.id,
                idempotency_key="qris-key",
                reference="qris-order",
                order_id="qris-order",
                amount=quote.amount,
                status="creating",
                environment="production",
                installation_order_id=order.id,
            )
            session.add(payment)
            session.flush()
            assert client.get(f"{path}/orders/current", headers=headers).json() == expected
            payment.environment = "sandbox"
            session.flush()
            assert client.get(f"{path}/orders/current", headers=headers).json() == {
                **expected,
                "qris": {"order_id": "qris-order", "environment": "sandbox", "status": "creating"},
            }
            payment.status = "pending"
            session.flush()
            assert client.get(f"{path}/orders/{order.id}", headers=headers).json() == {
                **expected,
                "qris": {"order_id": "qris-order", "environment": "sandbox", "status": "pending"},
            }
            assert (
                client.get(
                    f"/api/v1/locations/{other_location.id}/installation/orders/{order.id}",
                    headers={"Authorization": "Bearer other"},
                ).status_code
                == 404
            )
            order.status, order.fulfillment_status = "paid", "completed"
            payment.status = "settlement"
            session.flush()
            assert client.get(f"{path}/orders/current", headers=headers).json() is None
            assert client.get(f"{path}/orders/{order.id}", headers=headers).json()["qris"] == {
                "order_id": "qris-order",
                "environment": "sandbox",
                "status": "settlement",
            }
            admin.is_active = False
            session.flush()
            assert client.get(f"{path}/orders/current", headers=headers).status_code == 403
        finally:
            session.close()
            outer.rollback()
    engine.dispose()
