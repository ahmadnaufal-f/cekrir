from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from cekrir.db.model.base import Base


class LocationMember(Base):
    __tablename__ = "location_members"
    __table_args__ = (Index("location_members_user_id_idx", "user_id"),)

    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("cekrir_user.id", ondelete="CASCADE"), primary_key=True
    )


class CameraDevice(Base):
    __tablename__ = "camera_devices"
    __table_args__ = (Index("camera_devices_location_id_idx", "location_id"),)

    camera_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("locations.id", ondelete="CASCADE"), nullable=False
    )


class EspDevice(Base):
    __tablename__ = "esp_devices"

    device_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    credential_hash: Mapped[str | None] = mapped_column(String(64))
    last_seen_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True, precision=3))


class CctvCamera(Base):
    __tablename__ = "cctv_cameras"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(stream_url_encrypted, username_encrypted, password_encrypted) = 3 OR "
            "(tuya_device_id IS NOT NULL AND "
            "num_nonnulls(stream_url_encrypted, username_encrypted, password_encrypted) = 0)",
            name="connection",
        ),
        Index("ix_cctv_cameras_location_id", "location_id"),
        UniqueConstraint("tuya_device_id", name="cctv_cameras_tuya_device_id_key"),
        Index(
            "ix_cctv_cameras_delivery_location",
            "location_id",
            unique=True,
            postgresql_where=text("is_delivery_camera"),
        ),
    )
    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("locations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    stream_url_encrypted: Mapped[str | None] = mapped_column(Text)
    username_encrypted: Mapped[str | None] = mapped_column(Text)
    password_encrypted: Mapped[str | None] = mapped_column(Text)
    tuya_device_id: Mapped[str | None] = mapped_column(String(100))
    is_delivery_camera: Mapped[bool] = mapped_column(server_default=false())


class LocationInvitation(Base):
    __tablename__ = "location_invitations"
    __table_args__ = (UniqueConstraint("location_id", "email"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"))
    inviter_id: Mapped[UUID] = mapped_column(ForeignKey("cekrir_user.id"))
    email: Mapped[str] = mapped_column(String(320), index=True)
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True))
    accepted_by: Mapped[UUID | None] = mapped_column(ForeignKey("cekrir_user.id"))


class FcmDevice(Base):
    __tablename__ = "fcm_devices"
    __table_args__ = (Index("ix_fcm_devices_user_id", "user_id"),)
    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("cekrir_user.id", ondelete="CASCADE"),
        nullable=False,
    )
    token: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class FcmDeviceLocation(Base):
    __tablename__ = "fcm_device_locations"
    device_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("fcm_devices.id", ondelete="CASCADE"), primary_key=True
    )
    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True
    )
