"""Create provider-independent installation quote and order records."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261203_0015"
down_revision = "20261125_0014"
branch_labels = None
depends_on = None


def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    timestamp = postgresql.TIMESTAMP(timezone=True, precision=3)
    op.create_table(
        "installation_quotes",
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "location_id", uuid, sa.ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "admin_user_id",
            uuid,
            sa.ForeignKey("cekrir_user.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("address_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("address_key_id", sa.String(128), nullable=False),
        sa.Column("product_code", sa.String(100), nullable=False),
        sa.Column("pricing_version", sa.String(100), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default=sa.text("'IDR'")),
        sa.Column("expires_at", timestamp, nullable=False),
        sa.Column(
            "created_at", timestamp, nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_installation_quotes_amount_positive")),
        sa.CheckConstraint("currency = 'IDR'", name=op.f("ck_installation_quotes_currency_idr")),
        sa.UniqueConstraint(
            "id", "location_id", "admin_user_id", name="installation_quote_owner_key"
        ),
    )
    op.create_table(
        "installation_orders",
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("quote_id", uuid, nullable=False),
        sa.Column("location_id", uuid, nullable=False),
        sa.Column("admin_user_id", uuid, nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("provider_reference", sa.String(128), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column(
            "fulfillment_status",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'not_started'"),
        ),
        sa.Column(
            "created_at", timestamp, nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")
        ),
        sa.ForeignKeyConstraint(
            ["quote_id", "location_id", "admin_user_id"],
            [
                "installation_quotes.id",
                "installation_quotes.location_id",
                "installation_quotes.admin_user_id",
            ],
            name="installation_order_quote_owner_fkey",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("quote_id", name="installation_order_quote_key"),
        sa.UniqueConstraint(
            "admin_user_id",
            "location_id",
            "idempotency_key",
            name="installation_order_idempotency_key",
        ),
        sa.UniqueConstraint("provider_reference", name="installation_order_provider_reference_key"),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'expired')",
            name=op.f("ck_installation_orders_status"),
        ),
        sa.CheckConstraint(
            "fulfillment_status IN ('not_started', 'pending', 'in_progress', 'completed')",
            name=op.f("ck_installation_orders_fulfillment_status"),
        ),
        sa.CheckConstraint(
            "status = 'paid' OR fulfillment_status = 'not_started'",
            name=op.f("ck_installation_orders_fulfillment_requires_payment"),
        ),
    )
    op.create_index(
        "installation_order_one_active_per_location",
        "installation_orders",
        ["location_id"],
        unique=True,
        postgresql_where=sa.text(
            "status = 'pending' OR (status = 'paid' AND fulfillment_status <> 'completed')"
        ),
    )


def downgrade():
    op.drop_table("installation_orders")
    op.drop_table("installation_quotes")
