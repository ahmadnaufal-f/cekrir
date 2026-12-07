from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column

from cekrir.db.model.base import Base


class Payment(Base):
    __tablename__ = "payment"
    __table_args__ = (
        CheckConstraint("amount > 0 AND amount <= 10000000", name="amount_range"),
        CheckConstraint("currency = 'IDR'", name="currency_idr"),
        CheckConstraint(
            "order_id IS NOT NULL OR status = 'draft'", name="status_draft_or_midtrans"
        ),
        Index("payment_user_idempotency_key_key", "user_id", "idempotency_key", unique=True),
        Index("payment_midtrans_order_id_key", "order_id", unique=True),
        Index("payment_midtrans_user_created_idx", "user_id", "environment", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("cekrir_user.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    reference: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'IDR'"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'draft'"))
    midtrans_status: Mapped[str | None] = mapped_column(String(32))
    simulated_settlement: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    order_id: Mapped[str | None] = mapped_column(String(50))
    transaction_id: Mapped[str | None] = mapped_column(String(100))
    midtrans_border_qr_url: Mapped[str | None] = mapped_column(String(512))
    midtrans_standard_qr_url: Mapped[str | None] = mapped_column(String(512))
    environment: Mapped[str | None] = mapped_column(String(16))
    installation_order_id: Mapped[UUID | None] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("installation_orders.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True, precision=3),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
