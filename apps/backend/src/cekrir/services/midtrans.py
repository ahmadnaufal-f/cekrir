"""Midtrans Core API client. Transactions remain owned by their creating user."""

from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import InstallationOrder, InstallationQuote, Payment


class MidtransError(Exception):
    pass


class MidtransConflict(Exception):
    pass


class MidtransNotFound(Exception):
    pass


def _request(
    settings: Settings, method: str, path: str, *, payload: dict | None = None
) -> httpx.Response:
    if not settings.midtrans_server_key or not settings.midtrans_server_key.get_secret_value():
        raise MidtransError("Midtrans server key is not configured")
    host = (
        "https://api.sandbox.midtrans.com"
        if settings.midtrans_environment == "sandbox"
        else "https://api.midtrans.com"
    )
    try:
        response = httpx.request(
            method,
            host + path,
            json=payload,
            auth=(settings.midtrans_server_key.get_secret_value(), ""),
            timeout=15,
            follow_redirects=False,
        )
    except httpx.HTTPError as exc:
        raise MidtransError(
            f"Midtrans connection failed ({type(exc).__name__}); check status before retrying"
        ) from exc
    if not 200 <= response.status_code < 300:
        if response.status_code == 401:
            raise MidtransError(
                "Midtrans authentication failed (HTTP 401); check the server key and environment"
            )
        if response.status_code == 403:
            raise MidtransError(
                "Midtrans denied the request (HTTP 403); check account and QRIS permissions"
            )
        raise MidtransError(
            f"Midtrans request failed with HTTP {response.status_code}; check transaction status"
        )
    return response


def _owned(
    session: Session, user_id: UUID, order_id: str, settings: Settings
) -> Payment:
    row = session.scalar(select(Payment).where(Payment.order_id == order_id))
    if not row or row.user_id != user_id or row.environment != settings.midtrans_environment:
        raise MidtransNotFound("Transaction not found")
    return row


def _update(
    session: Session, row: Payment, response: httpx.Response
) -> Payment:
    try:
        data = response.json()
        if not isinstance(data, dict) or data.get("order_id") != row.order_id:
            raise ValueError("Invalid order")
        transaction_id = str(UUID(data["transaction_id"]))
        status = data["transaction_status"]
        if Decimal(str(data["gross_amount"])) != Decimal(row.amount):
            raise ValueError("Unexpected amount")
        if not isinstance(status, str) or not 1 <= len(status) <= 32:
            raise ValueError("Invalid status")
    except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
        raise MidtransError("Invalid Midtrans response; check transaction status") from exc
    row.transaction_id = transaction_id
    row.status = status
    if row.installation_order_id is not None and status == "settlement":
        order = session.scalar(
            select(InstallationOrder)
            .where(
                InstallationOrder.id == row.installation_order_id,
                InstallationOrder.admin_user_id == row.user_id,
            )
            .with_for_update()
        )
        if order is not None and order.status == "pending":
            order.status = "paid"
    session.commit()
    session.refresh(row)
    return row


def create(
    session: Session, user_id: UUID, settings: Settings, order_id: str, amount: int,
    installation_order_id: UUID | None = None,
) -> Payment:
    if not settings.midtrans_server_key or not settings.midtrans_server_key.get_secret_value():
        raise MidtransError("Midtrans server key is not configured")
    if installation_order_id is not None:
        order_details = session.execute(
            select(InstallationOrder, InstallationQuote.amount, InstallationQuote.currency)
            .join(InstallationQuote, InstallationQuote.id == InstallationOrder.quote_id)
            .where(
                InstallationOrder.id == installation_order_id,
                InstallationOrder.admin_user_id == user_id,
            )
            .with_for_update(of=InstallationOrder)
        ).one_or_none()
        if order_details is None:
            raise MidtransNotFound("Installation order not found")
        order, quoted_amount, currency = order_details
        if order.status != "pending" or amount != quoted_amount or currency != "IDR":
            raise MidtransConflict("Installation order is not payable or the amount does not match")
        existing = session.scalar(
            select(Payment.id).where(
                Payment.installation_order_id == installation_order_id,
                Payment.status.in_(("creating", "pending", "settlement", "capture")),
            )
        )
        if existing is not None:
            raise MidtransConflict("An active payment already exists for this installation order")
    # Reserve the order ID before contacting Midtrans. Never automatically retry a charge.
    inserted = session.scalar(
        insert(Payment)
        .values(
            order_id=order_id,
            user_id=user_id,
            idempotency_key=f"midtrans:{uuid4()}",
            reference=order_id,
            amount=amount,
            currency="IDR",
            installation_order_id=installation_order_id,
            environment=settings.midtrans_environment,
            status="creating",
        )
        .on_conflict_do_nothing(index_elements=["order_id"])
        .returning(Payment.order_id)
    )
    session.commit()
    if not inserted:
        raise MidtransConflict(
            "Order ID already exists; check its status instead of creating it again"
        )
    row = _owned(session, user_id, order_id, settings)
    response = _request(
        settings,
        "POST",
        "/v2/charge",
        payload={
            "payment_type": "qris",
            "transaction_details": {"order_id": order_id, "gross_amount": amount},
        },
    )
    return _update(session, row, response)


def list_transactions(
    session: Session, user_id: UUID, settings: Settings
) -> list[Payment]:
    return list(
        session.scalars(
            select(Payment)
            .where(
                Payment.user_id == user_id,
                Payment.environment == settings.midtrans_environment,
                Payment.order_id.is_not(None),
            )
            .order_by(Payment.created_at.desc())
            .limit(100)
        )
    )


def status(
    session: Session, user_id: UUID, settings: Settings, order_id: str
) -> Payment:
    row = _owned(session, user_id, order_id, settings)
    return _update(session, row, _request(settings, "GET", f"/v2/{order_id}/status"))


def cancel(
    session: Session, user_id: UUID, settings: Settings, order_id: str
) -> Payment:
    row = _owned(session, user_id, order_id, settings)
    return _update(session, row, _request(settings, "POST", f"/v2/{order_id}/cancel"))


def qr(session: Session, user_id: UUID, settings: Settings, order_id: str) -> bytes:
    row = _owned(session, user_id, order_id, settings)
    if not row.transaction_id:
        raise MidtransConflict("Transaction ID unavailable; check transaction status first")
    try:
        transaction_id = str(UUID(row.transaction_id))
    except ValueError as exc:
        raise MidtransError("Invalid stored transaction ID") from exc
    response = _request(settings, "GET", f"/v2/qris/{transaction_id}/qr-code")
    if not response.content.startswith(b"\x89PNG\r\n\x1a\n") or len(response.content) > 2_000_000:
        raise MidtransError("Midtrans returned an invalid QR image")
    return response.content
