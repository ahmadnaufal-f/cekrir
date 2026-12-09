from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.middleware import RequirePermission
from cekrir.services import installation
from cekrir.validation.installation import (
    InstallationOrderInput,
    InstallationOrderRead,
    InstallationQuoteInput,
)
from cekrir.validation.payments import IdempotencyKey

router = APIRouter(prefix="/api/v1/locations/{location_id}/installation", tags=["installation"])


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, installation.InstallationForbidden):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, installation.InstallationNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=503, detail=str(exc))


@router.post(
    "/quotes",
    dependencies=[Depends(RequirePermission("locations:manage"))],
    include_in_schema=False,
)
def create_quote(
    location_id: UUID,
    payload: InstallationQuoteInput,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        installation.unavailable(session, admin_id, location_id)
    except (
        installation.InstallationForbidden,
        installation.InstallationNotFound,
        installation.InstallationUnavailable,
    ) as exc:
        raise _error(exc) from exc


@router.post(
    "/orders",
    dependencies=[Depends(RequirePermission("locations:manage"))],
    include_in_schema=False,
)
def create_order(
    location_id: UUID,
    payload: InstallationOrderInput,
    idempotency_key: IdempotencyKey,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        installation.unavailable(session, admin_id, location_id)
    except (
        installation.InstallationForbidden,
        installation.InstallationNotFound,
        installation.InstallationUnavailable,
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
