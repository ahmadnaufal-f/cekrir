from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

ShipmentStatus = Literal["pending", "in_transit", "delivered", "exception"]


class LocationRead(BaseModel):
    id: UUID
    name: str
    esp_device_id: str | None
    onboarding_complete: bool
    camera_ids: list[str]


class FrameDetection(BaseModel):
    resi_number: str
    location_id: UUID | None = None
    shipment_id: UUID | None = None
    created: bool
    tracking: dict | None = None


class CameraFrameResult(BaseModel):
    detected_count: int = 0
    ambiguous: bool = False
    detections: list[FrameDetection] = Field(default_factory=list)


class TrackingEvent(BaseModel):
    occurred_at: datetime
    description: str = Field(min_length=1, max_length=1000)
    location: str | None = Field(default=None, max_length=200)


class TrackingSnapshot(BaseModel):
    status: ShipmentStatus
    summary: str = Field(min_length=1, max_length=1000)
    history: list[TrackingEvent] = Field(default_factory=list, max_length=100)


class ShipmentRead(TrackingSnapshot):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    resi_number: str
    location_id: UUID | None = None
    courier: str | None
    source: Literal["manual", "camera", "screenshot"]
    camera_id: str | None
    provider: str
    created_at: datetime
    checked_at: datetime
    last_detected_at: datetime | None
    photo_status: Literal["not_requested", "pending", "ready", "unavailable"]
    photo_captured_at: datetime | None

    @computed_field
    @property
    def photo_url(self) -> str | None:
        if self.photo_status == "ready":
            return f"/api/v1/shipments/{self.id}/photo"
        return None


class DetectionResult(BaseModel):
    created: bool
    shipment: ShipmentRead
    tracking: dict | None = None


class PackageRead(ShipmentRead):
    sender_name: str | None
    product_names: list[str]


VisibleShipment = PackageRead | ShipmentRead


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    shipment_id: UUID
    title: str
    message: str
    created_at: datetime


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: Literal["admin", "member"]
    is_active: bool
    created_at: datetime


class TokenRead(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    refresh_expires_in: int
    user: UserRead
    location_id: UUID | None = None
    esp_device_id: str | None = None


class VerificationPending(BaseModel):
    detail: str = "Check your email for a verification link."


class RegistrationPending(VerificationPending):
    location_id: UUID | None = None
    esp_device_id: str | None = None


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reference: str
    amount: int
    currency: Literal["IDR"]
    status: str
    created_at: datetime
