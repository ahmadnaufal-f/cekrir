"""Add screenshot as a shipment source.

Revision ID: 20261205_0015
Revises: 20261125_0014
"""

from alembic import op

revision = "20261205_0015"
down_revision = "20261125_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE \"ShipmentSource\" ADD VALUE IF NOT EXISTS 'screenshot'")


def downgrade() -> None:
    # PostgreSQL cannot remove an enum value directly. Preserve rows as manual.
    op.execute("UPDATE shipment SET source = 'manual' WHERE source = 'screenshot'")
    op.execute('ALTER TYPE "ShipmentSource" RENAME TO "ShipmentSource_old"')
    op.execute("CREATE TYPE \"ShipmentSource\" AS ENUM ('manual', 'camera')")
    op.execute(
        'ALTER TABLE shipment ALTER COLUMN source TYPE "ShipmentSource" '
        'USING source::text::"ShipmentSource"'
    )
    op.execute('DROP TYPE "ShipmentSource_old"')
