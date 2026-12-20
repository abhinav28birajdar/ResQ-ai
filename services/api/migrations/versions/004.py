"""Routine notification preferences are distinct from emergency drill delivery."""

from alembic import op

from services.api.routine import Base

revision = "004"
down_revision = "003"


def upgrade():
    Base.metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    raise RuntimeError("Restore an isolated backup")
