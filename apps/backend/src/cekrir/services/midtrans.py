"""Midtrans Core API client. Transactions remain owned by their creating user."""

from decimal import Decimal, InvalidOperation
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import MidtransTransaction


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
            "Midtrans request failed; check transaction status before retrying"
        ) from exc
    if not 200 <= response.status_code < 300:
        raise MidtransError(
            f"Midtrans request failed with HTTP {response.status_code}; check transaction status"
        )
    return response


def _owned(
    session: Session, user_id: UUID, order_id: str, settings: Settings
) -> MidtransTransaction:
    row = session.get(MidtransTransaction, order_id)
    if not row or row.user_id != user_id or row.environment != settings.midtrans_environment:
        raise MidtransNotFound("Transaction not found")
    return row


def _update(
    session: Session, row: MidtransTransaction, response: httpx.Response
) -> MidtransTransaction:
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
    session.commit()
    session.refresh(row)
    return row


def create(
    session: Session, user_id: UUID, settings: Settings, order_id: str, amount: int
) -> MidtransTransaction:
    if not settings.midtrans_server_key or not settings.midtrans_server_key.get_secret_value():
        raise MidtransError("Midtrans server key is not configured")
    # Reserve the order ID before contacting Midtrans. Never automatically retry a charge.
    inserted = session.scalar(
        insert(MidtransTransaction)
        .values(
            order_id=order_id,
            user_id=user_id,
            amount=amount,
            environment=settings.midtrans_environment,
            status="creating",
        )
        .on_conflict_do_nothing(index_elements=["order_id"])
        .returning(MidtransTransaction.order_id)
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
) -> list[MidtransTransaction]:
    return list(
        session.scalars(
            select(MidtransTransaction)
            .where(
                MidtransTransaction.user_id == user_id,
                MidtransTransaction.environment == settings.midtrans_environment,
            )
            .order_by(MidtransTransaction.created_at.desc())
            .limit(100)
        )
    )


def status(
    session: Session, user_id: UUID, settings: Settings, order_id: str
) -> MidtransTransaction:
    row = _owned(session, user_id, order_id, settings)
    return _update(session, row, _request(settings, "GET", f"/v2/{order_id}/status"))


def cancel(
    session: Session, user_id: UUID, settings: Settings, order_id: str
) -> MidtransTransaction:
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
