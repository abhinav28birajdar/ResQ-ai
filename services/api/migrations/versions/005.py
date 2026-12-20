"""Non-flood incident types remain independent of flood predictions."""

from alembic import op

from services.api.database import now
from services.api.schema_v1 import Event, Source

revision = "005"
down_revision = "004"


def upgrade():
    hazards = ("heat", "drought", "storm")
    op.bulk_insert(
        Event.__table__,
        [
            {
                "region": region,
                "hazard": hazard,
                "label": "Local drill",
                "drill": True,
                "created_at": now(),
            }
            for region in ("Pune", "Mumbai")
            for hazard in hazards
        ],
    )
    op.bulk_insert(
        Source.__table__,
        [
            {
                "name": hazard,
                "status": "enabled",
                "updated_at": now(),
                "created_at": now(),
            }
            for hazard in hazards
        ],
    )


def downgrade():
    raise RuntimeError("Restore an isolated backup")
