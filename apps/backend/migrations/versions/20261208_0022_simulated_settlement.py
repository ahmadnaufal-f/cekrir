"""Record provider status separately from sandbox simulated settlement."""

import sqlalchemy as sa
from alembic import op

revision = "20261208_0022"
down_revision = "20261208_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment", sa.Column("midtrans_status", sa.String(32)))
    op.add_column(
        "payment",
        sa.Column("simulated_settlement", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute("UPDATE payment SET midtrans_status = status WHERE order_id IS NOT NULL")


def downgrade() -> None:
    # Refuse to silently lose the distinction between simulations and real payments.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM payment WHERE simulated_settlement = true) THEN
                RAISE EXCEPTION 'Cannot downgrade while simulated settlements exist';
            END IF;
        END $$;
    """)
    op.drop_column("payment", "simulated_settlement")
    op.drop_column("payment", "midtrans_status")
