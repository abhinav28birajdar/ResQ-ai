"""Add a third drill district without recreating local records or permissions."""

from alembic import op

from services.api.database import now
from services.api.schema_v1 import Event, Jurisdiction

revision = "008"
down_revision = "007"


def upgrade():
    op.bulk_insert(Jurisdiction.__table__, [{"name": "Nagpur"}])
    hazards = (
        "flood",
        "earthquake",
        "landslide",
        "cyclone",
        "wildfire",
        "heat",
        "drought",
        "storm",
    )
    op.bulk_insert(
        Event.__table__,
        [
            {
                "region": "Nagpur",
                "hazard": hazard,
                "label": "Local drill",
                "drill": True,
                "created_at": now(),
            }
            for hazard in hazards
        ],
    )


def downgrade():
    raise RuntimeError("Restore an isolated backup")
