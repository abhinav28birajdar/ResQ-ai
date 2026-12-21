"""Add private check-ins and regional community moderation."""

from alembic import op

from services.api.schema_v4 import Base

revision = "009"
down_revision = "008"


def upgrade():
    Base.metadata.create_all(op.get_bind())


def downgrade():
    raise RuntimeError("Restore an isolated backup")
