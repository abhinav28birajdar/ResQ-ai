"""Core drill data, authorization and PostGIS indexes."""

from alembic import op

from services.api import schema_v1 as schema
from services.api.database import now

revision = "001"
down_revision = None


def upgrade():
    conn = op.get_bind()
    schema.Base.metadata.create_all(conn, checkfirst=False)
    conn.execute(
        schema.Role.__table__.insert(),
        [
            {"name": name}
            for name in (
                "citizen",
                "operator",
                "admin",
                "responder",
                "ngo",
                "researcher",
            )
        ],
    )
    conn.execute(
        schema.Jurisdiction.__table__.insert(), [{"name": "Pune"}, {"name": "Mumbai"}]
    )
    hazards = ("flood", "earthquake", "landslide", "cyclone", "wildfire")
    conn.execute(
        schema.Event.__table__.insert(),
        [
            {"region": region, "hazard": h, "label": "Local drill"}
            for region in ("Pune", "Mumbai")
            for h in hazards
        ],
    )
    conn.execute(
        schema.Source.__table__.insert(),
        [{"name": h, "status": "enabled", "updated_at": now()} for h in hazards],
    )
    if conn.dialect.name != "postgresql":
        return
    # Install PostGIS as DBA before running this revision. Do not elevate the API user.
    op.execute(
        "ALTER TABLE reports ADD COLUMN geom geometry(Point,4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lng,lat),4326)) STORED"
    )
    op.execute("CREATE INDEX ix_reports_geom ON reports USING gist(geom)")
    op.execute(
        "ALTER TABLE shelters ADD COLUMN geom geometry(Point,4326) GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lng,lat),4326)) STORED"
    )
    op.execute("CREATE INDEX ix_shelters_geom ON shelters USING gist(geom)")
    policies = {
        "reports": """(uid=current_setting('resq.uid',true)::int
            OR (region=current_setting('resq.region',true) AND
               (current_setting('resq.role',true)='operator' OR
                (current_setting('resq.role',true)='responder' AND
                 responder_id=current_setting('resq.uid',true)::int))))""",
        "reviews": "report_id IN (SELECT id FROM reports)",
        "evidence": "report_id IN (SELECT id FROM reports)",
        "media": "evidence_id IN (SELECT id FROM evidence)",
        "incidents": "report_id IN (SELECT id FROM reports)",
        "assignments": "incident_id IN (SELECT id FROM incidents)",
        "stock": """org_id IN (SELECT id FROM organizations WHERE region=current_setting('resq.region',true))
            AND (current_setting('resq.role',true)='operator' OR
            (current_setting('resq.role',true)='ngo' AND org_id=current_setting('resq.org',true)::int))""",
        "movements": "stock_id IN (SELECT id FROM stock)",
        "requests": """region=current_setting('resq.region',true) AND
           (current_setting('resq.role',true)='operator' OR actor_id=current_setting('resq.uid',true)::int
            OR (current_setting('resq.role',true)='ngo' AND org_id=current_setting('resq.org',true)::int AND status!='pending'))""",
        "reservations": "stock_id IN (SELECT id FROM stock)",
        "allocations": "reservation_id IN (SELECT id FROM reservations)",
    }
    for table, condition in policies.items():
        condition = condition.replace(
            "current_setting('resq.uid',true)::int",
            "NULLIF(current_setting('resq.uid',true),'')::int",
        ).replace(
            "current_setting('resq.org',true)::int",
            "NULLIF(current_setting('resq.org',true),'')::int",
        )
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY scope_{table} ON {table} USING (current_setting('resq.role',true)='system' OR ({condition}))"
        )


def downgrade():
    raise RuntimeError(
        "Restore an isolated pre-migration backup rather than dropping operational records"
    )
