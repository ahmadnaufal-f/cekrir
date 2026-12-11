from datetime import UTC, datetime
from typing import Protocol

import httpx
from pydantic import ValidationError

from cekrir.config import Settings
from cekrir.schemas import TrackingEvent, TrackingSnapshot
from cekrir.services import binderbyte
from cekrir.validation.tracking import BinderByteInput


class TrackingUnavailable(Exception):
    pass


class TrackingProvider(Protocol):
    name: str

    def lookup(self, resi_number: str, courier: str) -> TrackingSnapshot: ...


class DemoTrackingProvider:
    """Offline fixture: never contacts a courier or represents real tracking data."""

    name = "demo"

    def lookup(self, resi_number: str, courier: str) -> TrackingSnapshot:
        return TrackingSnapshot(
            status="in_transit",
            summary="Demo: package in transit. No courier API has been called.",
            history=[
                TrackingEvent(
                    occurred_at=datetime.now(UTC),
                    description="Demo barcode registered for tracking",
                    location="Demo sorting hub",
                )
            ],
        )


class BinderByteTrackingProvider:
    """Adapt BinderByte tracking to the persisted shipment contract."""

    name = "binderbyte"

    def __init__(self, settings: Settings):
        self.settings = settings

    def lookup(self, resi_number: str, courier: str) -> TrackingSnapshot:
        try:
            data = binderbyte.check_tracking(
                self.settings, BinderByteInput(resi_number=resi_number, courier=courier)
            )
            status = data["summary"].get("status")
            if not isinstance(status, str) or not status.strip():
                raise ValueError("Missing tracking status")
            normalized = status.strip().upper().replace("_", " ")
            statuses = {
                "DELIVERED": "delivered",
                "ON PROCESS": "in_transit",
                "ON TRANSIT": "in_transit",
                "IN TRANSIT": "in_transit",
                "PENDING": "pending",
                "EXCEPTION": "exception",
                "FAILED": "exception",
                "RETURNED": "exception",
            }
            if normalized not in statuses:
                raise ValueError("Unknown tracking status")
            history = []
            for item in data["history"]:
                if len(history) == 100:
                    break
                if not isinstance(item, dict):
                    continue
                try:
                    date = datetime.fromisoformat(item["date"])
                    description = item["desc"]
                    if not isinstance(description, str) or not description.strip():
                        continue
                    location = item.get("location")
                    history.append(TrackingEvent(
                        occurred_at=date,
                        description=description.strip()[:1000],
                        location=location[:200] if isinstance(location, str) else None,
                    ))
                except (KeyError, TypeError, ValueError, ValidationError):
                    continue
            return TrackingSnapshot(status=statuses[normalized], summary=status.strip()[:1000], history=history)
        except (binderbyte.BinderByteUnavailable, ValueError, TypeError, ValidationError) as exc:
            raise TrackingUnavailable("Tracking provider is temporarily unavailable") from exc


class HttpTrackingProvider:
    """Calls a normalized gateway; see docs/integrations.md for its contract."""

    name = "http"

    def __init__(self, settings: Settings):
        self.url = str(settings.tracking_api_url)
        self.headers = (
            {"Authorization": f"Bearer {settings.tracking_api_key.get_secret_value()}"}
            if settings.tracking_api_key
            else {}
        )

    def lookup(self, resi_number: str, courier: str) -> TrackingSnapshot:
        try:
            response = httpx.post(
                self.url,
                json={"resi_number": resi_number, "courier": courier},
                headers=self.headers,
                timeout=10.0,
                follow_redirects=False,
            )
            response.raise_for_status()
            return TrackingSnapshot.model_validate(response.json())
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            # Never surface upstream bodies, credentials, or request URLs to clients.
            raise TrackingUnavailable("Tracking provider is temporarily unavailable") from exc


def build_tracking_provider(settings: Settings) -> TrackingProvider:
    if settings.tracking_provider == "binderbyte":
        return BinderByteTrackingProvider(settings)
    if settings.tracking_provider == "http":
        return HttpTrackingProvider(settings)
    return DemoTrackingProvider()
