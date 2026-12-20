"""Retry queue for encrypted evidence deletion."""

from alembic import op

from services.api.objects import Base

revision = "006"
down_revision = "005"


def upgrade():
    Base.metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    raise RuntimeError("Restore an isolated backup")
