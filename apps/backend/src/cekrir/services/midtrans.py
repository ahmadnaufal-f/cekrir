"""Midtrans Core API client. Transactions remain owned by their creating user."""

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cekrir.config import Settings
from cekrir.db.model import InstallationOrder, Payment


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


def _qr_action_url(data: dict, environment: str, action_name: str) -> str | None:
    allowed_hosts = (
        {"api.sandbox.midtrans.com", "merchants-app.sbx.midtrans.com"}
        if environment == "sandbox" else {"api.midtrans.com"}
    )
    actions = data.get("actions")
    if not isinstance(actions, list):
        return None
    for action in actions:
        if not isinstance(action, dict) or action.get("name") != action_name:
            continue
        url = action.get("url")
        if not isinstance(url, str) or action.get("method") != "GET":
            continue
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if (
            parsed.scheme == "https"
            and parsed.netloc in allowed_hosts
            and not parsed.query
            and not parsed.fragment
            and len(url) <= 512
            and re.fullmatch(
                r"/v4/qris/(?:gopay/)?[A-Za-z0-9_-]+/qr-code"
                if action_name == "generate-qr-code-v2"
                else r"/v2/qris/[0-9a-fA-F-]{36}/qr-code",
                parsed.path,
            )
            and (action_name != "generate-qr-code" or parsed.netloc.startswith("api."))
        ):
            return url
    return None


def _update(
    session: Session, row: Payment, response: httpx.Response, *, simulate_cancel: bool = False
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
        if status == "settlement" and data.get("fraud_status") not in (None, "accept"):
            raise ValueError("Settlement did not pass fraud checks")
    except (ValueError, KeyError, TypeError, InvalidOperation) as exc:
        raise MidtransError("Invalid Midtrans response; check transaction status") from exc
    if simulate_cancel and status != "cancel":
        raise MidtransConflict("Midtrans did not confirm cancellation; payment was not simulated")
    row.transaction_id = transaction_id
    row.midtrans_status = status
    if simulate_cancel:
        row.simulated_settlement = True
    elif status != "cancel":
        row.simulated_settlement = False
    row.status = (
        "settlement"
        if row.environment == "sandbox" and row.simulated_settlement and status == "cancel"
        else status
    )
    border_url = _qr_action_url(data, row.environment, "generate-qr-code-v2")
    if border_url is not None:
        row.midtrans_border_qr_url = border_url
    standard_url = _qr_action_url(data, row.environment, "generate-qr-code")
    if standard_url is not None and urlsplit(standard_url).path.split("/")[3] == transaction_id:
        row.midtrans_standard_qr_url = standard_url
    if row.installation_order_id is not None and row.status == "settlement":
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
            select(InstallationOrder, InstallationOrder.amount, InstallationOrder.currency)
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
    return _update(
        session,
        row,
        _request(settings, "POST", f"/v2/{order_id}/cancel"),
        simulate_cancel=settings.midtrans_environment == "sandbox",
    )


def qr(
    session: Session, user_id: UUID, settings: Settings, order_id: str, variant: str
) -> bytes:
    row = _owned(session, user_id, order_id, settings)
    standard_url = row.midtrans_standard_qr_url
    if not standard_url and row.transaction_id:
        try:
            transaction_id = str(UUID(row.transaction_id))
            host = (
                "api.sandbox.midtrans.com" if row.environment == "sandbox" else "api.midtrans.com"
            )
            standard_url = f"https://{host}/v2/qris/{transaction_id}/qr-code"
        except ValueError:
            pass
    candidates = []
    if variant == "bordered":
        candidates.append(("generate-qr-code-v2", row.midtrans_border_qr_url))
    if variant in ("bordered", "standard"):
        candidates.append(("generate-qr-code", standard_url))
    attempted = False
    for name, stored_url in candidates:
        action = {"actions": [{"name": name, "method": "GET", "url": stored_url}]}
        url = _qr_action_url(action, row.environment, name)
        if url is None:
            continue
        if name == "generate-qr-code" and (
            not row.transaction_id or urlsplit(url).path.split("/")[3] != row.transaction_id
        ):
            continue
        attempted = True
        try:
            if urlsplit(url).netloc.startswith("api."):
                response = _request(settings, "GET", urlsplit(url).path)
            else:
                response = httpx.get(url, timeout=15, follow_redirects=False)
                response.raise_for_status()
            if (
                response.content.startswith(b"\x89PNG\r\n\x1a\n")
                and len(response.content) <= 2_000_000
            ):
                return response.content
        except (httpx.HTTPError, MidtransError):
            continue
    if not attempted:
        raise MidtransConflict("Requested QR URL unavailable; check transaction status")
    raise MidtransError("Midtrans QR image request failed")
