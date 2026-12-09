"""Move quote snapshots into installation orders and remove the quote table."""

import sqlalchemy as sa
from alembic import op

revision = "20261210_0023"
down_revision = "20261208_0022"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("installation_orders", sa.Column("address_ciphertext", sa.LargeBinary()))
    op.add_column("installation_orders", sa.Column("address_key_id", sa.String(128)))
    op.add_column("installation_orders", sa.Column("product_code", sa.String(100)))
    op.add_column("installation_orders", sa.Column("pricing_version", sa.String(100)))
    op.add_column("installation_orders", sa.Column("amount", sa.Integer()))
    op.add_column("installation_orders", sa.Column("currency", sa.String(3)))
    op.add_column("installation_orders", sa.Column("legacy_quote_id", sa.Uuid()))
    op.add_column(
        "installation_orders", sa.Column("legacy_quote_expires_at", sa.DateTime(timezone=True))
    )
    op.execute("""
        UPDATE installation_orders AS o SET
          address_ciphertext=q.address_ciphertext, address_key_id=q.address_key_id,
          product_code=q.product_code, pricing_version=q.pricing_version,
          amount=q.amount, currency=q.currency, legacy_quote_id=q.id,
          legacy_quote_expires_at=q.expires_at
        FROM installation_quotes AS q WHERE o.quote_id=q.id
    """)
    # Preserve quotes that never became orders as expired historical records.
    op.execute("""
        INSERT INTO installation_orders
          (quote_id, location_id, admin_user_id, idempotency_key, status, fulfillment_status,
           created_at, address_ciphertext, address_key_id, product_code, pricing_version,
           amount, currency, legacy_quote_id, legacy_quote_expires_at)
        SELECT q.id, q.location_id, q.admin_user_id, 'legacy-quote-' || q.id::text,
          'expired', 'not_started', q.created_at, q.address_ciphertext, q.address_key_id,
          q.product_code, q.pricing_version, q.amount, q.currency, q.id, q.expires_at
        FROM installation_quotes AS q
        WHERE NOT EXISTS (SELECT 1 FROM installation_orders AS o WHERE o.quote_id=q.id)
    """)
    op.drop_constraint(
        "installation_order_quote_owner_fkey", "installation_orders", type_="foreignkey"
    )
    op.drop_constraint("installation_order_quote_key", "installation_orders", type_="unique")
    op.drop_column("installation_orders", "quote_id")
    for column in (
        "address_ciphertext",
        "address_key_id",
        "product_code",
        "pricing_version",
        "amount",
        "currency",
    ):
        op.alter_column("installation_orders", column, nullable=False)
    op.alter_column("installation_orders", "currency", server_default="IDR")
    op.create_foreign_key(
        "installation_order_location_fkey",
        "installation_orders",
        "locations",
        ["location_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "installation_order_admin_fkey",
        "installation_orders",
        "cekrir_user",
        ["admin_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "installation_order_legacy_quote_key", "installation_orders", ["legacy_quote_id"]
    )
    op.create_check_constraint(
        "ck_installation_orders_amount_positive", "installation_orders", "amount > 0"
    )
    op.create_check_constraint(
        "ck_installation_orders_currency_idr", "installation_orders", "currency = 'IDR'"
    )
    op.drop_table("installation_quotes")


def downgrade():
    raise RuntimeError("This data-preserving consolidation cannot be downgraded automatically")
