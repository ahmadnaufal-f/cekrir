from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from cekrir.db.session import get_session
from cekrir.services import devices


def registered_esp(
    device_id: str,
    session: Annotated[Session, Depends(get_session)],
) -> tuple[str, UUID]:
    try:
        return devices.lookup_registered_esp(session, device_id)
    except devices.DeviceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
