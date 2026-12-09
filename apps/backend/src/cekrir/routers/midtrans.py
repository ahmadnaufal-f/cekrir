import hashlib
import hmac
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from cekrir.db.model import Payment
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.middleware import RequirePermission
from cekrir.services import midtrans

router = APIRouter(prefix="/api/v1/midtrans/transactions", tags=["midtrans"])
OrderId = Annotated[str, Path(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")]


class TransactionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    gross_amount: int = Field(strict=True, gt=0, le=10_000_000)
    installation_order_id: UUID | None = None


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    order_id: str
    transaction_id: str | None
    amount: int
    status: str
    midtrans_status: str | None
    simulated_settlement: bool
    environment: str
    installation_order_id: UUID | None
    created_at: datetime


def call(operation, *args):
    try:
        return operation(*args)
    except midtrans.MidtransNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except midtrans.MidtransConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except midtrans.MidtransError as exc:
        raise HTTPException(502, str(exc)) from exc


class MidtransNotification(BaseModel):
    order_id: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    status_code: str = Field(min_length=1, max_length=10)
    gross_amount: str = Field(min_length=1, max_length=32)
    signature_key: str = Field(min_length=128, max_length=128)


@router.post("/notifications")
def payment_notification(
    payload: MidtransNotification, request: Request, session: Session = Depends(get_session)
):
    settings = request.app.state.settings
    key = settings.midtrans_server_key
    if not key or not key.get_secret_value():
        raise HTTPException(503, "Midtrans server key is not configured")
    message = payload.order_id + payload.status_code + payload.gross_amount + key.get_secret_value()
    expected = hashlib.sha512(message.encode()).hexdigest()
    if not hmac.compare_digest(expected, payload.signature_key.lower()):
        raise HTTPException(401, "Invalid Midtrans signature")
    payment = session.scalar(
        select(Payment).where(
            Payment.order_id == payload.order_id,
            Payment.environment == settings.midtrans_environment,
        )
    )
    if payment is None:
        raise HTTPException(404, "Transaction not found")
    call(midtrans.status, session, payment.user_id, settings, payment.order_id)
    return {"detail": "Notification processed"}


@router.post(
    "",
    response_model=TransactionRead,
    status_code=201,
    dependencies=[Depends(RequirePermission("payments:create"))],
)
def create_transaction(
    payload: TransactionCreate,
    request: Request,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    return call(
        midtrans.create,
        session,
        user_id,
        request.app.state.settings,
        payload.order_id,
        payload.gross_amount,
        payload.installation_order_id,
    )


@router.get(
    "",
    response_model=list[TransactionRead],
    dependencies=[Depends(RequirePermission("payments:read"))],
)
def list_transactions(
    request: Request, user_id: UUID = Depends(get_user_id), session: Session = Depends(get_session)
):
    return midtrans.list_transactions(session, user_id, request.app.state.settings)


@router.get(
    "/{order_id}",
    response_model=TransactionRead,
    dependencies=[Depends(RequirePermission("payments:read"))],
)
def transaction_status(
    order_id: OrderId,
    request: Request,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    return call(midtrans.status, session, user_id, request.app.state.settings, order_id)


@router.get(
    "/{order_id}/qr/bordered",
    dependencies=[Depends(RequirePermission("payments:read"))],
    responses={200: {"content": {"image/png": {}}}},
)
def transaction_bordered_qr(
    order_id: OrderId,
    request: Request,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    image = call(midtrans.qr, session, user_id, request.app.state.settings, order_id, "bordered")
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.get(
    "/{order_id}/qr/standard",
    dependencies=[Depends(RequirePermission("payments:read"))],
    responses={200: {"content": {"image/png": {}}}},
)
def transaction_standard_qr(
    order_id: OrderId,
    request: Request,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    image = call(midtrans.qr, session, user_id, request.app.state.settings, order_id, "standard")
    return Response(image, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.post(
    "/{order_id}/cancel",
    response_model=TransactionRead,
    dependencies=[Depends(RequirePermission("payments:create"))],
)
def cancel_transaction(
    order_id: OrderId,
    request: Request,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    return call(midtrans.cancel, session, user_id, request.app.state.settings, order_id)
