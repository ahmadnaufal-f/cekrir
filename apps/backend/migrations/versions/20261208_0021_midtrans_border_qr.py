"""Store Midtrans's bordered QR action URL on the payment."""

import sqlalchemy as sa
from alembic import op

revision = "20261208_0021"
down_revision = "20261208_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment", sa.Column("midtrans_border_qr_url", sa.String(512)))
    op.add_column("payment", sa.Column("midtrans_standard_qr_url", sa.String(512)))


def downgrade() -> None:
    op.drop_column("payment", "midtrans_standard_qr_url")
    op.drop_column("payment", "midtrans_border_qr_url")
