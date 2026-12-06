"""Store QRIS transaction ownership and reconciliation state."""

import sqlalchemy as sa
from alembic import op

revision = "20261206_0017"
down_revision = "20261203_0016"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "midtrans_transactions",
        sa.Column("order_id", sa.String(50), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("cekrir_user.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("environment", sa.String(16), nullable=False),
        sa.Column("transaction_id", sa.String(100)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_midtrans_transactions_user_created", "midtrans_transactions", ["user_id", "created_at"]
    )


def downgrade():
    op.drop_table("midtrans_transactions")
