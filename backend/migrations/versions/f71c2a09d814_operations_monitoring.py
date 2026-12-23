"""Add device addresses and measurement outcomes."""
from alembic import op
import sqlalchemy as sa

revision = "f71c2a09d814"
down_revision = "d34991be163b"
branch_labels = None
depends_on = None


def upgrade():
    # Older installations may have created the baseline directly from models.
    inspector = sa.inspect(op.get_bind())
    device_columns = {c["name"] for c in inspector.get_columns("devices")}
    if "ip_address" not in device_columns:
        op.add_column("devices", sa.Column("ip_address", sa.String(45), nullable=True))
    measurement_columns = {c["name"] for c in inspector.get_columns("ping_measurements")}
    if "check_status" not in measurement_columns:
        op.add_column("ping_measurements", sa.Column("check_status", sa.String(20), nullable=False, server_default="unknown"))
    if "error" not in measurement_columns:
        op.add_column("ping_measurements", sa.Column("error", sa.String(255), nullable=True))


def downgrade():
    op.drop_column("ping_measurements", "error")
    op.drop_column("ping_measurements", "check_status")
    op.drop_column("devices", "ip_address")
