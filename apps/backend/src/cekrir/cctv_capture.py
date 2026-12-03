"""Capture a JPEG from a CCTV stream using FFmpeg."""

import subprocess
from urllib.parse import quote, urlsplit, urlunsplit


class CaptureError(RuntimeError):
    pass


def capture_jpeg(rtsp_url: str, username: str, password: str) -> bytes:
    """Return one JPEG without logging camera credentials."""
    try:
        parsed = urlsplit(rtsp_url)
        if (
            parsed.scheme not in {"rtsp", "rtmp", "rtmps"}
            or not parsed.hostname
            or "@" in parsed.netloc
        ):
            raise ValueError
        if not username or not password:
            raise ValueError
        netloc = f"{quote(username, safe='')}:{quote(password, safe='')}@{parsed.netloc}"
        source = urlunsplit(parsed._replace(netloc=netloc))
    except ValueError as exc:
        raise CaptureError("Set a stream URL and separate username/password") from exc

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
    ]
    if parsed.scheme == "rtsp":
        command.extend(["-rtsp_transport", "tcp", "-timeout", "10000000"])
    command.extend(
        [
            "-i",
            source,
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "mjpeg",
            "pipe:1",
        ]
    )
    try:
        result = subprocess.run(command, capture_output=True, timeout=15, check=False)
    except FileNotFoundError as exc:
        raise CaptureError("FFmpeg is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise CaptureError("CCTV capture timed out after 15 seconds") from exc
    if (
        result.returncode != 0
        or not result.stdout.startswith(b"\xff\xd8")
        or not result.stdout.endswith(b"\xff\xd9")
    ):
        # FFmpeg stderr may include the credential-bearing RTSP URL.
        raise CaptureError("CCTV capture failed; check LAN access, credentials, and stream URL")
    return result.stdout
