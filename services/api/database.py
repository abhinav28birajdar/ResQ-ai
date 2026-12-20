"""Connection, transaction and key boundaries shared by API and worker."""

import os
from contextlib import contextmanager
from contextvars import ContextVar

worker_engine = ContextVar("worker_engine", default=None)
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.types import Text, TypeDecorator

ENV = os.getenv("RESQ_ENV", "development")
if ENV not in {"development", "test", "staging", "production"}:
    raise RuntimeError("Unrecognized RESQ_ENV")
LOCAL = ENV in {"development", "test"}
DATA = Path(os.getenv("RESQ_DATA", ".local")).resolve()
DATA.mkdir(parents=True, exist_ok=True)
ORIGIN = os.getenv("RESQ_ORIGIN", "").rstrip("/")
if not LOCAL and not ORIGIN.startswith("https://"):
    raise RuntimeError("Configure HTTPS RESQ_ORIGIN")
url = os.getenv("RESQ_DATABASE_URL") or URL.create(
    "sqlite", database=str(DATA / "resq.db")
)
SQLITE = str(url).startswith("sqlite")
if not LOCAL and SQLITE:
    raise RuntimeError("Use PostgreSQL in staging or production")
engine = create_engine(
    url,
    hide_parameters=True,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False, "timeout": 15} if SQLITE else {},
)

if SQLITE:

    @event.listens_for(engine, "connect")
    def sqlite_config(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA synchronous=FULL")


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def now(**delta) -> str:
    return iso(datetime.now(UTC) + timedelta(**delta))


@lru_cache(maxsize=1)
def key():
    return (DATA / "secret.key").read_bytes().strip()


def initialize_keys():
    path = DATA / "secret.key"
    if not path.exists():
        if not LOCAL or (SQLITE and (DATA / "resq.db").exists()):
            raise RuntimeError(
                "Missing secret.key. Install or restore the protected data key."
            )
        with open(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as stream:
            stream.write(Fernet.generate_key())
    Fernet(key())


class Private(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return (
            Fernet(key()).encrypt(value.encode()).decode()
            if value is not None
            else None
        )

    def process_result_value(self, value, dialect):
        return (
            Fernet(key()).decrypt(value.encode()).decode()
            if value is not None
            else None
        )


def scope(db, role="", uid=0, region="", org_id=0):
    """Transaction-local PostgreSQL RLS context, discarded on commit/rollback."""
    if not SQLITE:
        for name, value in {
            "role": role,
            "uid": uid,
            "region": region,
            "org": org_id or 0,
        }.items():
            db.execute(
                text("SELECT set_config(:name,:value,true)"),
                {"name": "resq." + name, "value": str(value)},
            )


@contextmanager
def transaction(*, write=False, system=False, bind=None):
    with (
        Session(bind or worker_engine.get() or engine, expire_on_commit=False) as db,
        db.begin(),
    ):
        if SQLITE and write:
            db.execute(text("BEGIN IMMEDIATE"))
        if system:
            scope(db, "system")
        yield db
