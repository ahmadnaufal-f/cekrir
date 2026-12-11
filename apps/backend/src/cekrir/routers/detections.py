from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from cekrir.config import Settings
from cekrir.db.repository import AmbiguousShipmentDetection
from cekrir.db.session import get_session
from cekrir.dependencies import get_detection_settings, get_provider, get_publisher
from cekrir.middleware import RequirePermission
from cekrir.schemas import CameraFrameResult, DetectionResult
from cekrir.services import detections, devices, esp_cctv_capture
from cekrir.services.barcodes import InvalidCameraFrame
from cekrir.services.cctv_photos import schedule_photo
from cekrir.services.notifications import NotificationPublisher
from cekrir.services.tracking import TrackingProvider
from cekrir.validation.camera import jpeg_frame
from cekrir.validation.device_auth import registered_esp
from cekrir.validation.shipments import CameraCourierInput, CameraFrameInput, DetectionInput

router = APIRouter(prefix="/api/v1", tags=["detections"])
camera_router = APIRouter(prefix="/api/v1/detections", tags=["detections"])
device_router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


@device_router.post("/{device_id}/cctv/{camera_id}/capture", status_code=202)
def capture_device_cctv(
    camera_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    device: tuple[str, UUID] = Depends(registered_esp),
    session: Session = Depends(get_session),
):
    location_id = device[1]
    try:
        camera = devices._cctv_at_location(session, location_id, camera_id)
        stream_url, username, password = devices.camera_connection(
            camera, request.app.state.settings
        )
    except devices.DeviceNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except devices.CameraConnectionUnavailable as exc:
        raise HTTPException(409, str(exc)) from exc
    except devices.EncryptionNotConfigured as exc:
        raise HTTPException(503, str(exc)) from exc
    capture_id = uuid4()
    path = esp_cctv_capture.snapshot_path(
        request.app.state.settings.cctv_photo_dir, location_id, camera_id, capture_id
    )
    background_tasks.add_task(
        esp_cctv_capture.capture_snapshot, path, stream_url, username, password,
        request.app.state.settings, camera_id, capture_id,
    )
    return {"capture_id": capture_id, "status": "queued"}


@device_router.post(
    "/{device_id}/frames",
    response_model=CameraFrameResult,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def ingest_device_frame(
    metadata: Annotated[CameraCourierInput, Query()],
    request: Request,
    background_tasks: BackgroundTasks,
    device: tuple[str, UUID] = Depends(registered_esp),
    frame: bytes = Depends(jpeg_frame),
    session: Session = Depends(get_session),
    provider: TrackingProvider = Depends(get_provider),
    publisher: NotificationPublisher = Depends(get_publisher),
    settings: Settings | None = Depends(get_detection_settings),
):
    device_id, location_id = device
    try:
        result = await run_in_threadpool(
            detections.ingest_esp_frame,
            frame,
            device_id,
            metadata,
            session,
            provider,
            publisher,
            settings,
            location_id=location_id,
        )
        for detection in result.detections:
            if detection.shipment_id is not None:
                schedule_photo(
                    session,
                    detection.shipment_id,
                    request,
                    background_tasks,
                    location_id=location_id,
                )
        return result
    except InvalidCameraFrame as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AmbiguousShipmentDetection as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/detections",
    response_model=DetectionResult,
    dependencies=[Depends(RequirePermission("detections:create", allow_ingest_key=True))],
)
def ingest_detection(
    payload: DetectionInput,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    provider: TrackingProvider = Depends(get_provider),
    publisher: NotificationPublisher = Depends(get_publisher),
    settings: Settings | None = Depends(get_detection_settings),
):
    try:
        result = detections.ingest_detection(session, payload, provider, publisher, settings)
    except AmbiguousShipmentDetection as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if schedule_photo(
        session, result.shipment.id, request, background_tasks, source_id=payload.camera_id
    ):
        result.shipment.photo_status = "pending"
    return result


@camera_router.post(
    "/frame",
    response_model=CameraFrameResult,
    dependencies=[Depends(RequirePermission("detections:create", allow_ingest_key=True))],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def ingest_camera_frame(
    metadata: Annotated[CameraFrameInput, Query()],
    request: Request,
    background_tasks: BackgroundTasks,
    frame: bytes = Depends(jpeg_frame),
    session: Session = Depends(get_session),
    provider: TrackingProvider = Depends(get_provider),
    publisher: NotificationPublisher = Depends(get_publisher),
    settings: Settings | None = Depends(get_detection_settings),
):
    try:
        result = await run_in_threadpool(
            detections.ingest_frame, frame, metadata, session, provider, publisher, settings
        )
        for detection in result.detections:
            if detection.shipment_id is not None:
                schedule_photo(
                    session,
                    detection.shipment_id,
                    request,
                    background_tasks,
                    source_id=metadata.camera_id,
                )
        return result
    except InvalidCameraFrame as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AmbiguousShipmentDetection as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
