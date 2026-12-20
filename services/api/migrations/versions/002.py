"""Add identity and session tables."""

from alembic import op

from services.api.schema_v2 import Base

revision = "002"
down_revision = "001"


def upgrade():
    Base.metadata.create_all(op.get_bind(), checkfirst=False)


def downgrade():
    Base.metadata.drop_all(op.get_bind())
