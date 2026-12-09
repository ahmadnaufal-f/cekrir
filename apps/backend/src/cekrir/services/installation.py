"""Location-scoped installation orders."""

import base64
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import InstallationOrder, Location, Payment, Role, User
from cekrir.validation.installation import (
    InstallationAddress,
    InstallationOrderRead,
    InstallationQrisRead,
    InstallationQuoteRead,
)


class InstallationForbidden(Exception):
    pass


class InstallationNotFound(Exception):
    pass


class InstallationUnavailable(Exception):
    pass


class InstallationConflict(Exception):
    pass


def _address_cipher(settings: Settings) -> Fernet:
    key = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"cekrir-installation-address-v1"
    ).derive(settings.jwt_secret_key.get_secret_value().encode())
    return Fernet(base64.urlsafe_b64encode(key))


def require_owner(session: Session, admin_id: UUID, location_id: UUID) -> None:
    user = session.scalar(select(User).join(Role).where(User.id == admin_id, Role.code == "admin"))
    if user is None or not user.is_active or user.email_verified_at is None:
        raise InstallationForbidden("Insufficient role")
    if not session.scalar(
        select(Location.id).where(Location.id == location_id, Location.admin_user_id == admin_id)
    ):
        raise InstallationNotFound("Location not found")


def preview_quote(
    session: Session,
    admin_id: UUID,
    location_id: UUID,
    address: InstallationAddress,
    settings: Settings,
) -> InstallationQuoteRead:
    require_owner(session, admin_id, location_id)
    session.scalar(select(Location.id).where(Location.id == location_id).with_for_update())
    existing = session.scalar(
        select(InstallationOrder).where(
            InstallationOrder.location_id == location_id, InstallationOrder.status == "pending"
        )
    )
    if existing is not None:
        try:
            same = (
                _address_cipher(settings).decrypt(existing.address_ciphertext)
                == address.model_dump_json().encode()
            )
        except (ValueError, TypeError, InvalidToken) as exc:
            raise InstallationUnavailable("Cannot verify stored installation address") from exc
        if not same:
            raise InstallationConflict("An active installation order already exists")
        order = _order_read(session, existing, settings)
    else:
        order = create_order(
            session, admin_id, location_id, address, f"frontend-{uuid4()}", settings
        )
    return InstallationQuoteRead(
        id=str(order.id), amount=order.amount, expires_at=datetime.now(UTC) + timedelta(minutes=30)
    )


def _order_read(
    session: Session, order: InstallationOrder, settings: Settings
) -> InstallationOrderRead:
    payment = (
        session.scalar(
            select(Payment)
            .where(
                Payment.installation_order_id == order.id,
                Payment.user_id == order.admin_user_id,
                Payment.amount == order.amount,
                Payment.currency == order.currency,
                Payment.order_id.is_not(None),
                or_(
                    and_(
                        Payment.status.in_(("pending", "creating")),
                        Payment.environment == settings.midtrans_environment,
                        order.status == "pending",
                    ),
                    and_(Payment.status == "settlement", order.status == "paid"),
                ),
            )
            .order_by(Payment.created_at.desc())
            .limit(1)
        )
        if order.status in ("pending", "paid")
        else None
    )
    return InstallationOrderRead(
        id=order.id,
        amount=order.amount,
        currency=order.currency,
        status=order.status,
        checkout_url=(payment.midtrans_border_qr_url or payment.midtrans_standard_qr_url)
        if payment and order.status == "pending"
        else None,
        qris=InstallationQrisRead(
            order_id=payment.order_id, environment=payment.environment, status=payment.status
        )
        if payment
        and payment.order_id
        and (
            (order.status == "paid" and payment.status == "settlement")
            or (order.status == "pending" and payment.status in ("pending", "creating"))
        )
        else None,
    )


def current_order(
    session: Session, admin_id: UUID, location_id: UUID, settings: Settings
) -> InstallationOrderRead | None:
    require_owner(session, admin_id, location_id)
    order = session.scalar(
        select(InstallationOrder).where(
            InstallationOrder.location_id == location_id,
            or_(
                InstallationOrder.status == "pending",
                and_(
                    InstallationOrder.status == "paid",
                    InstallationOrder.fulfillment_status != "completed",
                ),
            ),
        )
    )
    return _order_read(session, order, settings) if order else None


def get_order(
    session: Session, admin_id: UUID, location_id: UUID, order_id: UUID, settings: Settings
) -> InstallationOrderRead:
    require_owner(session, admin_id, location_id)
    order = session.scalar(
        select(InstallationOrder).where(
            InstallationOrder.location_id == location_id, InstallationOrder.id == order_id
        )
    )
    if order is None:
        raise InstallationNotFound("Order not found")
    return _order_read(session, order, settings)


def create_order(
    session: Session,
    admin_id: UUID,
    location_id: UUID,
    address: InstallationAddress,
    key: str,
    settings: Settings,
    amount: int | None = None,
) -> InstallationOrderRead:
    require_owner(session, admin_id, location_id)
    session.scalar(select(Location.id).where(Location.id == location_id).with_for_update())
    existing = session.scalar(
        select(InstallationOrder).where(
            InstallationOrder.location_id == location_id,
            InstallationOrder.admin_user_id == admin_id,
            InstallationOrder.idempotency_key == key,
        )
    )
    if existing:
        try:
            same = (
                _address_cipher(settings).decrypt(existing.address_ciphertext)
                == address.model_dump_json().encode()
            )
        except (ValueError, TypeError, InvalidToken) as exc:
            raise InstallationUnavailable("Cannot verify stored installation address") from exc
        if not same:
            raise InstallationConflict("Idempotency key was used for another address")
        return _order_read(session, existing, settings)
    if session.scalar(
        select(InstallationOrder.id).where(
            InstallationOrder.location_id == location_id,
            or_(
                InstallationOrder.status == "pending",
                and_(
                    InstallationOrder.status == "paid",
                    InstallationOrder.fulfillment_status != "completed",
                ),
            ),
        )
    ):
        raise InstallationConflict("An active installation order already exists")
    order = InstallationOrder(
        location_id=location_id,
        admin_user_id=admin_id,
        idempotency_key=key,
        status="pending",
        address_ciphertext=_address_cipher(settings).encrypt(address.model_dump_json().encode()),
        address_key_id="jwt-derived-v1",
        product_code="installation",
        pricing_version="configured-v1",
        amount=settings.installation_price if amount is None else amount,
        currency="IDR",
    )
    session.add(order)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise InstallationConflict("An installation order already exists") from exc
    session.refresh(order)
    return _order_read(session, order, settings)
