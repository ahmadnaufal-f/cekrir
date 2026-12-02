from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from cekrir.db.model.base import Base


class InstallationQuote(Base):
    __tablename__ = "installation_quotes"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("currency = 'IDR'", name="currency_idr"),
        UniqueConstraint("id", "location_id", "admin_user_id", name="installation_quote_owner_key"),
    )

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    location_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False
    )
    admin_user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("cekrir_user.id", ondelete="RESTRICT"), nullable=False
    )
    # Only authenticated encryption output belongs here; no plaintext address columns.
    address_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    address_key_id: Mapped[str] = mapped_column(String(128), nullable=False)
    product_code: Mapped[str] = mapped_column(String(100), nullable=False)
    pricing_version: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'IDR'"))
    expires_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True, precision=3), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True, precision=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )


class InstallationOrder(Base):
    __tablename__ = "installation_orders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["quote_id", "location_id", "admin_user_id"],
            [
                "installation_quotes.id",
                "installation_quotes.location_id",
                "installation_quotes.admin_user_id",
            ],
            name="installation_order_quote_owner_fkey",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("quote_id", name="installation_order_quote_key"),
        UniqueConstraint(
            "admin_user_id",
            "location_id",
            "idempotency_key",
            name="installation_order_idempotency_key",
        ),
        UniqueConstraint("provider_reference", name="installation_order_provider_reference_key"),
        CheckConstraint("status IN ('pending', 'paid', 'failed', 'expired')", name="status"),
        CheckConstraint(
            "fulfillment_status IN ('not_started', 'pending', 'in_progress', 'completed')",
            name="fulfillment_status",
        ),
        CheckConstraint(
            "status = 'paid' OR fulfillment_status = 'not_started'",
            name="fulfillment_requires_payment",
        ),
        Index(
            "installation_order_one_active_per_location",
            "location_id",
            unique=True,
            postgresql_where=text(
                "status = 'pending' OR (status = 'paid' AND fulfillment_status <> 'completed')"
            ),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    quote_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    admin_user_id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    fulfillment_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'not_started'")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True, precision=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
