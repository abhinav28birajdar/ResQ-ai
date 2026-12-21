"""Read-only check of the local SQLite drill. Never sends or displays identifiers."""

import json
import os
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services.api.settings import Settings
from services.worker.transport import routine_blockers


def inspect_local(env, at):
    handle = env.get("RESQ_ROUTINE_TEST_HANDLE", "")
    issues = routine_blockers(env, handle)
    try:
        config = Settings.read(env)
    except RuntimeError:
        return issues + ["invalid_configuration"]
    if env.get("RESQ_DATABASE_URL") or config.environment != "development":
        return issues + ["local_sqlite_only"]
    if issues:
        return issues
    path = Path(env.get("RESQ_DATA") or ROOT / ".local").resolve() / "resq.db"
    if not path.is_file():
        return ["database_missing"]
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            found = db.execute(
                """SELECT 1 FROM installations i
                   JOIN devices d ON d.id=i.device AND d.uid=i.uid
                   JOIN users u ON u.id=i.uid
                   WHERE i.handle=? AND i.active AND i.routine AND i.token IS NOT NULL
                   AND NOT d.revoked AND d.expires>? AND u.approved
                   AND NOT u.deleted AND NOT u.demo""",
                (handle, at),
            ).fetchone()
    except sqlite3.Error:
        return ["database_unavailable"]
    return [] if found else ["no_active_opt_in"]


if __name__ == "__main__":
    instant = (
        datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )
    blockers = inspect_local(os.environ, instant)
    print(
        json.dumps(
            {
                "local_gates": "blocked" if blockers else "passed",
                "reasons": blockers,
                "provider_verified": False,
                "message_sent": False,
            }
        )
    )
    sys.exit(2 if blockers else 0)
