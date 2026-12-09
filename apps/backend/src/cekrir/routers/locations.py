from io import BytesIO
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Path,
    Request,
    Response,
    status,
)
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from cekrir.cctv_capture import CaptureError, capture_jpeg
from cekrir.db.session import get_session
from cekrir.dependencies import get_user_id
from cekrir.middleware import RequirePermission
from cekrir.schemas import LocationRead
from cekrir.services import devices, esp_cctv_capture, invitations, location_management
from cekrir.validation.auth import EmailInput
from cekrir.validation.devices import CctvCreate, CctvRead, CctvUpdate
from cekrir.validation.locations import LocationCreate

router = APIRouter(prefix="/api/v1/locations", tags=["locations"])


@router.put(
    "/{location_id}/cctv/{camera_id}/captures/{capture_id}",
    dependencies=[Depends(RequirePermission("detections:create", allow_ingest_key=True))],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload_cctv_snapshot(
    location_id: UUID, camera_id: UUID, capture_id: UUID, request: Request,
    session: Session = Depends(get_session),
):
    if not getattr(request.state, "ingest_authenticated", False):
        raise HTTPException(401, "Ingestion key required")
    if request.headers.get("content-type", "").split(";")[0].lower() != "image/jpeg":
        raise HTTPException(415, "Content-Type must be image/jpeg")
    try:
        devices._cctv_at_location(session, location_id, camera_id)
    except devices.DeviceNotFound as exc:
        raise HTTPException(404, "CCTV camera not found at this location") from exc
    image_bytes = bytearray()
    async for chunk in request.stream():
        if len(image_bytes) + len(chunk) > 5 * 1024 * 1024:
            raise HTTPException(413, "JPEG exceeds 5 MiB")
        image_bytes.extend(chunk)
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format != "JPEG":
                raise ValueError("Not a JPEG")
            image.verify()
    except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Invalid JPEG image") from exc
    path = esp_cctv_capture.snapshot_path(
        request.app.state.settings.cctv_photo_dir, location_id, camera_id, capture_id
    )
    try:
        created = esp_cctv_capture.save_snapshot(path, bytes(image_bytes))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"capture_id": str(capture_id), "created": created}


@router.get(
    "/{location_id}/cctv/{camera_id}/captures/{capture_id}",
    dependencies=[Depends(RequirePermission("locations:manage"))],
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def read_esp_cctv_snapshot(
    location_id: UUID,
    camera_id: UUID,
    capture_id: UUID,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management._owned_location(session, location_id, admin_id)
        devices._cctv_at_location(session, location_id, camera_id)
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(404, str(exc)) from exc
    path = esp_cctv_capture.snapshot_path(
        request.app.state.settings.cctv_photo_dir, location_id, camera_id, capture_id
    )
    if not path.is_file():
        raise HTTPException(404, "Snapshot is pending or unavailable")
    return FileResponse(
        path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"}
    )


@router.get("/{location_id}/esp", dependencies=[Depends(RequirePermission("locations:manage"))])
def get_location_esp(
    location_id: UUID,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        esp = devices.get_location_esp(session, admin_id, location_id)
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "device_id": esp.device_id,
        "location_id": esp.location_id,
        "last_seen_at": esp.last_seen_at,
    }


@router.post(
    "/{location_id}/esp/credentials", dependencies=[Depends(RequirePermission("locations:manage"))]
)
def provision_esp(
    location_id: UUID,
    response: Response,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        result = devices.issue_esp_credential(session, admin_id, location_id)
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post(
    "/{location_id}/cctv",
    status_code=201,
    response_model=CctvRead,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def create_cctv(
    location_id: UUID,
    payload: CctvCreate,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return devices.add_cctv(session, request.app.state.settings, admin_id, location_id, payload)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except devices.TuyaCameraNotAvailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except devices.EncryptionNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get(
    "/{location_id}/cctv",
    response_model=list[CctvRead],
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def get_cctv(
    location_id: UUID,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return devices.list_cctv(session, admin_id, location_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/{location_id}/cctv/{camera_id}/capture",
    dependencies=[Depends(RequirePermission("locations:manage"))],
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def capture_cctv(
    location_id: UUID,
    camera_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management._owned_location(session, location_id, admin_id)
        camera = devices._cctv_at_location(session, location_id, camera_id)
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(404, str(exc)) from exc
    try:
        stream_url, username, password = devices.camera_connection(
            camera, request.app.state.settings
        )
    except devices.CameraConnectionUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    except devices.EncryptionNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    session.close()
    try:
        jpeg = capture_jpeg(stream_url, username, password)
    except CaptureError as exc:
        raise HTTPException(502, str(exc)) from exc
    headers = {"Cache-Control": "private, no-store"}
    settings = request.app.state.settings
    if camera_id in settings.cctv_forward_targets:
        capture_id = uuid4()
        path = esp_cctv_capture.snapshot_path(
            settings.cctv_photo_dir, location_id, camera_id, capture_id
        )
        esp_cctv_capture.save_snapshot(path, jpeg)
        background_tasks.add_task(
            esp_cctv_capture.forward_snapshot, settings, camera_id, capture_id, jpeg
        )
        headers["X-Capture-Id"] = str(capture_id)
    return Response(jpeg, media_type="image/jpeg", headers=headers)


@router.patch(
    "/{location_id}/cctv/{camera_id}",
    response_model=CctvRead,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def update_cctv(
    location_id: UUID,
    camera_id: UUID,
    payload: CctvUpdate,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return devices.update_cctv(
            session, request.app.state.settings, admin_id, location_id, camera_id, payload
        )
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except devices.TuyaCameraNotAvailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except devices.EncryptionNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.put(
    "/{location_id}/cctv/{camera_id}/delivery",
    response_model=CctvRead,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def select_delivery_camera(
    location_id: UUID,
    camera_id: UUID,
    request: Request,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return devices.select_delivery_camera(
            session, request.app.state.settings, admin_id, location_id, camera_id
        )
    except (devices.DeviceNotFound, location_management.LocationResourceNotFound) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except devices.TuyaCameraNotAvailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(
    "",
    response_model=list[LocationRead],
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def list_locations(admin_id: UUID = Depends(get_user_id), session: Session = Depends(get_session)):
    return location_management.list_owned_locations(session, admin_id)


@router.post(
    "",
    response_model=LocationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def create_location(
    payload: LocationCreate,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return location_management.create_location(session, admin_id, payload)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put(
    "/{location_id}/esp/{device_id}", dependencies=[Depends(RequirePermission("locations:manage"))]
)
def assign_esp(
    location_id: UUID,
    device_id: Annotated[
        str, Path(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    ],
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.assign_esp(session, location_id, admin_id, device_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except location_management.EspAlreadyAssigned as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"detail": "ESP assigned"}


@router.delete("/{location_id}/esp", dependencies=[Depends(RequirePermission("locations:manage"))])
def remove_esp(
    location_id: UUID,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.remove_esp(session, location_id, admin_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"detail": "ESP removed; onboarding is incomplete"}


@router.put(
    "/{location_id}/members/{user_id}",
    dependencies=[
        Depends(RequirePermission("locations:manage")),
        Depends(RequirePermission("users:read")),
    ],
)
def add_member(
    location_id: UUID,
    user_id: UUID,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.add_member(session, location_id, admin_id, user_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"detail": "Member assigned"}


@router.put(
    "/{location_id}/cameras/{camera_id}",
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def add_camera(
    location_id: UUID,
    camera_id: Annotated[str, Path(min_length=1, max_length=100)],
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.add_camera(session, location_id, admin_id, camera_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except location_management.CameraAlreadyAssigned as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"detail": "Camera assigned"}


@router.delete(
    "/{location_id}/members/{user_id}",
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def remove_member(
    location_id: UUID,
    user_id: UUID,
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.remove_member(session, location_id, admin_id, user_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"detail": "Member removed"}


@router.delete(
    "/{location_id}/cameras/{camera_id}",
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def remove_camera(
    location_id: UUID,
    camera_id: Annotated[str, Path(min_length=1, max_length=100)],
    admin_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        location_management.remove_camera(session, location_id, admin_id, camera_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"detail": "Camera removed"}


@router.post(
    "/{location_id}/invitations",
    status_code=201,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def invite_member(
    location_id: UUID,
    payload: EmailInput,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        return invitations.create(session, user_id, location_id, payload.email)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except invitations.MoveBlocked as exc:
        raise HTTPException(409, str(exc)) from exc


@router.delete(
    "/{location_id}/invitations/{invite_id}",
    status_code=204,
    dependencies=[Depends(RequirePermission("locations:manage"))],
)
def revoke_invitation(
    location_id: UUID,
    invite_id: UUID,
    user_id: UUID = Depends(get_user_id),
    session: Session = Depends(get_session),
):
    try:
        invitations.revoke(session, user_id, location_id, invite_id)
    except location_management.LocationResourceNotFound as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/invitations", dependencies=[Depends(RequirePermission("shipments:read"))])
def my_invitations(user_id: UUID = Depends(get_user_id), session: Session = Depends(get_session)):
    return invitations.preview(session, user_id)


@router.post(
    "/invitations/{invite_id}/accept", dependencies=[Depends(RequirePermission("shipments:read"))]
)
def accept_invitation(
    invite_id: UUID, user_id: UUID = Depends(get_user_id), session: Session = Depends(get_session)
):
    try:
        location_id = invitations.accept(session, user_id, invite_id)
        session.commit()
        return {"role": "member", "location_id": location_id}
    except invitations.InviteNotFound as exc:
        raise HTTPException(404, "Invitation unavailable") from exc
    except invitations.MoveBlocked as exc:
        raise HTTPException(409, str(exc)) from exc
