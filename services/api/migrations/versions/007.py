"""Bind cloud sessions to the original authentication time and provider identity."""

from alembic import op

from services.api.identity import Base

revision = "007"
down_revision = "006"


def upgrade():
    Base.metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    raise RuntimeError("Restore an isolated backup")
