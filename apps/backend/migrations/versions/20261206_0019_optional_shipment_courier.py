"""Allow detected shipments to have an unknown courier.

Revision ID: 20261206_0019
Revises: 20261206_0018
"""

import sqlalchemy as sa
from alembic import op

revision = "20261206_0019"
down_revision = "20261206_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("shipment", "courier", existing_type=sa.String(32), nullable=True)


def downgrade() -> None:
    # PostgreSQL rejects the downgrade if unknown couriers have not been resolved.
    op.alter_column("shipment", "courier", existing_type=sa.String(32), nullable=False)
