from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from cekrir.db.model import Payment
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.middleware import RequirePermission
from cekrir.routers.midtrans import TransactionRead
from cekrir.services import installation, midtrans
from cekrir.validation.installation import (
    InstallationOrderInput,
    InstallationOrderRead,
    InstallationQuoteInput,
    InstallationQuoteRead,
)
from cekrir.validation.payments import IdempotencyKey

router = APIRouter(prefix="/api/v1/locations/{location_id}/installation", tags=["installation"])


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, installation.InstallationForbidden):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, installation.InstallationNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, installation.InstallationConflict):
        return HTTPException(status_code=409, detail=str(exc))
    return HTTPException(status_code=503, detail=str(exc))


@router.post(
    "/quotes",
    response_model=InstallationQuoteRead,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def preview_quote(
    location_id: UUID,
    payload: InstallationQuoteInput,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return installation.preview_quote(
            session, admin_id, location_id, payload.address, request.app.state.settings
        )
    except (
        installation.InstallationForbidden,
        installation.InstallationNotFound,
        installation.InstallationUnavailable,
        installation.InstallationConflict,
    ) as exc:
        raise _error(exc) from exc


@router.post(
    "/orders",
    dependencies=[Depends(RequirePermission("locations:manage"))],
    response_model=InstallationOrderRead,
    status_code=201,
)
def create_order(
    location_id: UUID,
    payload: InstallationOrderInput,
    request: Request,
    idempotency_key: IdempotencyKey,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        if payload.quote_id is not None:
            if "payments:create" not in request.state.principal["permissions"]:
                raise HTTPException(status_code=403, detail="Insufficient role")
            try:
                order_id = UUID(payload.quote_id)
            except ValueError as exc:
                raise installation.InstallationNotFound("Installation order not found") from exc
            result = installation.get_order(
                session, admin_id, location_id, order_id, request.app.state.settings
            )
        else:
            result = installation.create_order(
                session,
                admin_id,
                location_id,
                payload.address,
                idempotency_key,
                request.app.state.settings,
            )
        if payload.quote_id is not None and result.status == "pending":
            start_payment(location_id, result.id, request, admin_id, session)
            result = installation.get_order(
                session, admin_id, location_id, result.id, request.app.state.settings
            )
        return result
    except (
        installation.InstallationForbidden,
        installation.InstallationNotFound,
        installation.InstallationUnavailable,
        installation.InstallationConflict,
    ) as exc:
        raise _error(exc) from exc


@router.get(
    "/orders/current",
    response_model=InstallationOrderRead | None,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def get_current_order(
    location_id: UUID,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return installation.current_order(
            session, admin_id, location_id, request.app.state.settings
        )
    except (installation.InstallationForbidden, installation.InstallationNotFound) as exc:
        raise _error(exc) from exc


@router.post(
    "/orders/{order_id}/payment",
    response_model=TransactionRead,
    dependencies=[Depends(RequirePermission("payments:create"))],
)
def start_payment(
    location_id: UUID,
    order_id: UUID,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        order = installation.get_order(
            session, admin_id, location_id, order_id, request.app.state.settings
        )
        if order.status != "pending":
            raise installation.InstallationConflict("Installation order is not payable")
        existing = session.scalar(
            select(Payment).where(
                Payment.installation_order_id == order_id,
                Payment.environment == request.app.state.settings.midtrans_environment,
                Payment.status.in_(("creating", "pending", "settlement", "capture")),
            )
        )
        if existing:
            return existing
        return midtrans.create(
            session,
            admin_id,
            request.app.state.settings,
            f"install-{uuid4().hex}",
            order.amount,
            order_id,
        )
    except (
        installation.InstallationForbidden,
        installation.InstallationNotFound,
        installation.InstallationConflict,
    ) as exc:
        raise _error(exc) from exc
    except midtrans.MidtransNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except midtrans.MidtransConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except midtrans.MidtransError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get(
    "/orders/{order_id}",
    response_model=InstallationOrderRead,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def get_order(
    location_id: UUID,
    order_id: UUID,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return installation.get_order(
            session, admin_id, location_id, order_id, request.app.state.settings
        )
    except (installation.InstallationForbidden, installation.InstallationNotFound) as exc:
        raise _error(exc) from exc
