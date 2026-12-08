"""Location-scoped installation order recovery; checkout is not enabled yet."""

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import InstallationOrder, InstallationQuote, Location, Payment, Role, User
from cekrir.validation.installation import InstallationOrderRead, InstallationQrisRead


class InstallationForbidden(Exception):
    pass


class InstallationNotFound(Exception):
    pass


class InstallationUnavailable(Exception):
    pass


def require_owner(session: Session, admin_id: UUID, location_id: UUID) -> None:
    user = session.scalar(select(User).join(Role).where(User.id == admin_id, Role.code == "admin"))
    if user is None or not user.is_active or user.email_verified_at is None:
        raise InstallationForbidden("Insufficient role")
    owned = session.scalar(
        select(Location.id).where(Location.id == location_id, Location.admin_user_id == admin_id)
    )
    if owned is None:
        raise InstallationNotFound("Location not found")


def current_order(
    session: Session, admin_id: UUID, location_id: UUID, settings: Settings
) -> InstallationOrderRead | None:
    require_owner(session, admin_id, location_id)
    row = session.execute(
        select(InstallationOrder, InstallationQuote)
        .join(InstallationQuote, InstallationQuote.id == InstallationOrder.quote_id)
        .where(
            InstallationOrder.location_id == location_id,
            or_(
                InstallationOrder.status == "pending",
                and_(
                    InstallationOrder.status == "paid",
                    InstallationOrder.fulfillment_status != "completed",
                ),
            ),
        )
    ).one_or_none()
    return _order_read(session, admin_id, settings, *row) if row else None


def get_order(
    session: Session, admin_id: UUID, location_id: UUID, order_id: UUID, settings: Settings
) -> InstallationOrderRead:
    require_owner(session, admin_id, location_id)
    row = session.execute(
        select(InstallationOrder, InstallationQuote)
        .join(InstallationQuote, InstallationQuote.id == InstallationOrder.quote_id)
        .where(InstallationOrder.location_id == location_id, InstallationOrder.id == order_id)
    ).one_or_none()
    if row is None:
        raise InstallationNotFound("Order not found")
    return _order_read(session, admin_id, settings, *row)


def _order_read(
    session: Session,
    admin_id: UUID,
    settings: Settings,
    order: InstallationOrder,
    quote: InstallationQuote,
) -> InstallationOrderRead:
    qris = None
    if order.status in ("pending", "paid"):
        payment_state = (
            Payment.status == "settlement"
            if order.status == "paid"
            else and_(
                Payment.status.in_(("creating", "pending")),
                Payment.environment == settings.midtrans_environment,
            )
        )
        payment = session.execute(
            select(Payment.order_id, Payment.status, Payment.environment)
            .where(
                Payment.installation_order_id == order.id,
                Payment.user_id == admin_id,
                Payment.amount == quote.amount,
                Payment.currency == quote.currency,
                Payment.order_id.is_not(None),
                Payment.environment.in_(("sandbox", "production")),
                payment_state,
            )
            .order_by(Payment.created_at.desc(), Payment.id.desc())
            .limit(1)
        ).one_or_none()
        if payment is not None:
            qris = InstallationQrisRead(
                order_id=payment.order_id,
                environment=payment.environment,
                status=payment.status,
            )
    return InstallationOrderRead(
        id=order.id, amount=quote.amount, currency=quote.currency, status=order.status, qris=qris
    )


def unavailable(session: Session, admin_id: UUID, location_id: UUID) -> None:
    require_owner(session, admin_id, location_id)
    raise InstallationUnavailable("Installation checkout is not available")
