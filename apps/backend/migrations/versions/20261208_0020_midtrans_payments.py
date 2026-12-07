"""Move Midtrans transactions into payments and link installation orders."""

import sqlalchemy as sa
from alembic import op

revision = "20261208_0020"
down_revision = "20261206_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment", sa.Column("order_id", sa.String(50)))
    op.add_column("payment", sa.Column("transaction_id", sa.String(100)))
    op.add_column("payment", sa.Column("environment", sa.String(16)))
    op.add_column("payment", sa.Column("installation_order_id", sa.Uuid()))
    op.create_foreign_key(
        "payment_installation_order_id_fkey", "payment", "installation_orders",
        ["installation_order_id"], ["id"], ondelete="RESTRICT",
    )
    op.create_index("payment_installation_order_id_idx", "payment", ["installation_order_id"])
    op.drop_constraint(op.f("ck_payment_status_draft"), "payment", type_="check")
    op.alter_column("payment", "status", existing_type=sa.String(20), type_=sa.String(32))
    op.create_check_constraint(
        op.f("ck_payment_status_draft_or_midtrans"),
        "payment",
        "order_id IS NOT NULL OR status = 'draft'",
    )
    op.create_index("payment_midtrans_order_id_key", "payment", ["order_id"], unique=True)
    op.create_index(
        "payment_midtrans_user_created_idx", "payment", ["user_id", "environment", "created_at"]
    )
    # Any uniqueness conflict aborts the transaction instead of silently dropping data.
    op.execute(
        """
        INSERT INTO payment
            (user_id, idempotency_key, reference, amount, currency, status,
             order_id, transaction_id, environment, created_at)
        SELECT user_id, 'midtrans-migration:' || md5(order_id), order_id, amount,
               'IDR', status, order_id, transaction_id, environment, created_at
        FROM midtrans_transactions
        """
    )
    # Link existing rows only where provider reference, owner and quote amount agree.
    op.execute(
        """
        UPDATE payment AS p SET installation_order_id = i.id
        FROM installation_orders AS i
        JOIN installation_quotes AS q ON q.id = i.quote_id
        WHERE p.order_id = i.provider_reference AND p.user_id = i.admin_user_id
          AND p.amount = q.amount AND p.currency = q.currency
        """
    )
    op.drop_table("midtrans_transactions")


def downgrade() -> None:
    raise RuntimeError("Downgrade would discard payment data; restore from a database backup")
