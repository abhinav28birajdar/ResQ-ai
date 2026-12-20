"""Delivery, water and district conversations."""

from alembic import op

from services.api.schema_v3 import Base

revision = "003"
down_revision = "002"


def upgrade():
    conn = op.get_bind()
    Base.metadata.create_all(conn, checkfirst=False)
    if conn.dialect.name != "postgresql":
        return
    op.execute(
        "ALTER TABLE regional_bulletins ADD COLUMN geom geometry(Geometry,4326) GENERATED ALWAYS AS (ST_SetSRID(ST_GeomFromGeoJSON(polygon::text),4326)) STORED"
    )
    op.execute("CREATE INDEX ix_area_polygon ON regional_bulletins USING gist(geom)")
    own = "uid=NULLIF(current_setting('resq.uid',true),'')::int"
    district = "region=current_setting('resq.region',true) AND current_setting('resq.role',true) in ('operator','admin')"
    for table, condition in {
        "water_plans": own,
        "district_threads": f"({own}) OR ({district})",
        "district_posts": "thread IN (SELECT id FROM district_threads)",
    }.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY scope_{table} ON {table} USING (current_setting('resq.role',true)='system' OR ({condition}))"
        )


def downgrade():
    raise RuntimeError("Restore an isolated backup")
