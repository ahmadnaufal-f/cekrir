"""Personal locations, location invitations and cloud-only CCTV records."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0016"
down_revision = "20261203_0015"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "cekrir_user",
        sa.Column("platform_admin", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE cekrir_user SET platform_admin = true WHERE role_id IN "
        "(SELECT id FROM roles WHERE code = 'admin')"
    )
    op.add_column(
        "locations", sa.Column("personal", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.create_table(
        "location_invitations",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "location_id",
            sa.Uuid,
            sa.ForeignKey("locations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("inviter_id", sa.Uuid, sa.ForeignKey("cekrir_user.id"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False, index=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_by", sa.Uuid, sa.ForeignKey("cekrir_user.id")),
        sa.UniqueConstraint("location_id", "email"),
    )
    for column in ("stream_url_encrypted", "username_encrypted", "password_encrypted"):
        op.alter_column("cctv_cameras", column, nullable=True)

    op.create_check_constraint(
        op.f("ck_cctv_cameras_connection"),
        "cctv_cameras",
        "num_nonnulls(stream_url_encrypted, username_encrypted, password_encrypted) = 3 OR "
        "(tuya_device_id IS NOT NULL AND "
        "num_nonnulls(stream_url_encrypted, username_encrypted, password_encrypted) = 0)",
    )


def downgrade():
    op.drop_constraint(op.f("ck_cctv_cameras_connection"), "cctv_cameras", type_="check")
    # Cloud-only cameras must be configured with stream credentials before downgrade.
    for column in ("stream_url_encrypted", "username_encrypted", "password_encrypted"):
        op.alter_column("cctv_cameras", column, nullable=False)
    op.drop_table("location_invitations")
    op.drop_column("locations", "personal")
    op.drop_column("cekrir_user", "platform_admin")
