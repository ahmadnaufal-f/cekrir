"""Capture a single location-scoped CCTV JPEG for an ESP event."""

import logging
import os
import time
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from cekrir.cctv_capture import CaptureError, capture_jpeg
from cekrir.config import Settings

logger = logging.getLogger(__name__)


def snapshot_path(root: Path, location_id: UUID, camera_id: UUID, capture_id: UUID) -> Path:
    return root / "esp-captures" / str(location_id) / str(camera_id) / f"{capture_id}.jpg"


def save_snapshot(path: Path, jpeg: bytes) -> bool:
    """Save atomically; repeated identical capture IDs are idempotent."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.parent / f".{path.name}.{uuid4().hex}.tmp"
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as output:
            output.write(jpeg)
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != jpeg:
                raise ValueError("Capture ID already belongs to another image") from None
            return False
        return True
    finally:
        temporary.unlink(missing_ok=True)


def forward_snapshot(settings: Settings, camera_id: UUID, capture_id: UUID, jpeg: bytes) -> None:
    target = settings.cctv_forward_targets.get(camera_id)
    if target is None:
        return
    base = str(settings.cctv_forward_base_url).rstrip("/")
    url = (
        f"{base}/api/v1/locations/{target.location_id}/cctv/"
        f"{target.camera_id}/captures/{capture_id}"
    )
    for attempt in range(3):
        try:
            response = httpx.put(
                url,
                content=jpeg,
                headers={"Content-Type": "image/jpeg", "X-Ingest-Key": (
                    settings.cctv_forward_ingest_key.get_secret_value()
                )},
                timeout=20,
                follow_redirects=False,
            )
            response.raise_for_status()
            logger.info("CCTV snapshot %s uploaded to VM", capture_id)
            return
        except httpx.HTTPError as exc:
            # Do not log remote response bodies or credentials.
            if attempt == 2:
                logger.warning("CCTV snapshot %s upload failed: %s", capture_id, type(exc).__name__)
            else:
                time.sleep(attempt + 1)


def capture_snapshot(
    path: Path, stream_url: str, username: str, password: str,
    settings: Settings | None = None, camera_id: UUID | None = None,
    capture_id: UUID | None = None,
) -> None:
    try:
        jpeg = capture_jpeg(stream_url, username, password)
        save_snapshot(path, jpeg)
    except (CaptureError, OSError, ValueError) as exc:
        # Capture errors can contain stream credentials; log only their type.
        logger.warning("ESP CCTV snapshot failed: %s", type(exc).__name__)
        return
    if settings and camera_id and capture_id:
        forward_snapshot(settings, camera_id, capture_id, jpeg)
