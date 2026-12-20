"""Bounded, temporary browser workspaces for a single public preview process."""

import logging
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine
from sqlalchemy.pool import NullPool

from . import database

ENABLED = os.getenv("RESQ_HOSTED") == "1"
if ENABLED and (not database.SQLITE or os.getenv("RESQ_DATABASE_URL")):
    raise RuntimeError("Hosted exercises require a fresh temporary SQLite directory")

LIMIT = 64
IDLE = 3600
LOCK = threading.Lock()
PRIVATE = database.DATA / "drills"


@dataclass
class Exercise:
    db: Engine
    file: Path
    touched: float
    users: int = 0
    queued: bool = False


active: dict[str, Exercise] = {}


def provision(identifier):
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    path = PRIVATE / (identifier + ".sqlite")
    with (
        sqlite3.connect(database.DATA / "resq.db") as src,
        sqlite3.connect(path) as dst,
    ):
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
    src.close()
    dst.close()
    db = create_engine(
        URL.create("sqlite", database=str(path)),
        poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 8},
        hide_parameters=True,
    )

    @event.listens_for(db, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA max_page_count=6144")

    return Exercise(db, path, time.monotonic())


def expire():
    for name, entry in list(active.items()):
        if not entry.users and time.monotonic() - entry.touched > IDLE:
            entry.db.dispose()
            entry.file.unlink(missing_ok=True)
            del active[name]


@contextmanager
def browser_database(identifier, write):
    # A read on an untouched browser sees only the immutable migrated roster.
    if not re.fullmatch("[0-9a-f]{64}", identifier or ""):
        raise HTTPException(428, "Open the exercise in a browser with cookies enabled.")
    with LOCK:
        expire()
        entry = active.get(identifier)
        if entry is None and write:
            if len(active) >= LIMIT:
                raise HTTPException(503, "Exercise capacity reached. Retry later.")
            entry = provision(identifier)
            active[identifier] = entry
        if entry:
            entry.users += 1
    try:
        yield entry.db if entry else database.engine
    finally:
        if entry:
            with LOCK:
                entry.users -= 1
                if write:
                    entry.touched = time.monotonic()
                    entry.queued = True


def work(stop):
    from services.api.database import now
    from services.worker.engine import infer, run_one

    def sample(kind, args):
        # Hosted previews can only enqueue a fixed, server-owned sample.
        if kind != "report":
            raise ValueError("Preview media is disabled")
        return infer(kind, args), None

    while not stop.wait(1):
        (database.DATA / "worker.heartbeat").write_text(now())
        with LOCK:
            expire()
            batch = [item for item in active.values() if item.queued]
        for item in batch:
            if stop.is_set():
                return
            with LOCK:
                if not item.queued or item not in active.values():
                    continue
                item.users += 1
                item.queued = False
            token = database.worker_engine.set(item.db)
            try:
                more = run_one(sample)
            except Exception as exc:  # noqa: BLE001 - isolate failures across disposable sessions
                logging.getLogger(__name__).warning(
                    "Exercise worker failed (%s)", type(exc).__name__
                )
                more = True
            finally:
                database.worker_engine.reset(token)
                with LOCK:
                    item.users -= 1
                    item.queued |= more
