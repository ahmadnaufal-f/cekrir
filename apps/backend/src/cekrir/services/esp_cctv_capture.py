"""Capture a single location-scoped CCTV JPEG for an ESP event."""

import logging
import os
from pathlib import Path
from uuid import UUID

from cekrir.cctv_capture import CaptureError, capture_jpeg

logger = logging.getLogger(__name__)


def snapshot_path(root: Path, location_id: UUID, camera_id: UUID, capture_id: UUID) -> Path:
    return root / "esp-captures" / str(location_id) / str(camera_id) / f"{capture_id}.jpg"


def capture_snapshot(path: Path, stream_url: str, username: str, password: str) -> None:
    temporary = path.with_suffix(".tmp")
    try:
        jpeg = capture_jpeg(stream_url, username, password)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as output:
            output.write(jpeg)
        os.replace(temporary, path)
    except (CaptureError, OSError) as exc:
        # Capture errors can contain stream credentials; log only their type.
        logger.warning("ESP CCTV snapshot failed: %s", type(exc).__name__)
        temporary.unlink(missing_ok=True)
