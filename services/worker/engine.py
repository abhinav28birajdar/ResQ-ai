"""SQL-backed, bounded, retryable local analysis. No operational decisions."""

import json
import logging
import multiprocessing
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import aliased

from services.api import objects
from services.api.common import fields, notify
from services.api.community import erase
from services.api.database import key, now, transaction
from services.api.reports import CORE
from services.api.schema_v1 import (
    Evidence,
    Feedback,
    Job,
    Media,
    Mutation,
    Notification,
    Report,
    Source,
    User,
)

LOGGER = logging.getLogger("resq.worker")
MAX_ATTEMPTS = 3
TIMEOUT = 150


@dataclass(frozen=True)
class Lease:
    id: int
    kind: Literal["report", "media"]
    version: int
    report_id: int
    evidence_id: int | None


def claim():
    with transaction(write=True, system=True) as db:
        t = now()
        parent = aliased(Job)
        # An interrupted process leaves a renewable lease. New claims invalidate old results.
        due = or_(
            Job.status == "pending", and_(Job.status == "running", Job.due_at <= t)
        )
        job = db.scalar(
            select(Job)
            .where(
                due,
                Job.due_at <= t,
                or_(
                    Job.depends_on.is_(None),
                    Job.depends_on.in_(
                        select(parent.id).where(parent.status == "completed")
                    ),
                ),
            )
            .order_by(Job.due_at, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not job:
            return None
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            job.error = "Lease expired"
            job.updated_at = t
            return None
        job.attempts += 1
        job.status = "running"
        job.version += 1
        job.updated_at = t
        job.due_at = now(seconds=TIMEOUT + 30)
        return Lease(
            job.id,
            job.kind,
            job.version,
            job.payload["report_id"],
            job.payload.get("evidence_id"),
        )


class AnalysisDisabled(Exception):
    pass


def inputs(lease):
    with transaction(system=True) as db:
        report = db.get(Report, lease.report_id)
        if not report or report.withdrawn:
            return None
        if (
            db.scalar(select(Source.status).where(Source.name == report.hazard))
            != "enabled"
        ):
            raise AnalysisDisabled()
        if lease.kind == "media":
            evidence = db.get(Evidence, lease.evidence_id)
            if (
                not evidence
                or evidence.expires_at <= now()
                or evidence.report_id != report.id
            ):
                return None
            blob = db.scalar(
                select(Media.content).where(Media.evidence_id == evidence.id)
            )
            if not blob:
                return None
            return (objects.read(blob), evidence.type)
        if lease.kind == "report":
            peers = db.scalars(
                select(Report)
                .where(
                    Report.region == report.region,
                    ~Report.withdrawn,
                    Report.id != report.id,
                )
                .order_by(Report.created_at.desc(), Report.id.desc())
                .limit(100)
            )
            return (fields(report, CORE), [fields(peer, CORE) for peer in peers])
        raise ValueError("Unexpected job type")


def infer(kind, args):
    from services.intelligence.analysis import analyze_media, analyze_report

    if kind == "report":
        return analyze_report(*args)
    if kind == "media":
        return analyze_media(*args)
    raise ValueError("Unsupported inference")


def isolated(pipe, kind, args):
    try:
        pipe.send((infer(kind, args), None))
    except Exception as exc:  # noqa: BLE001 - never send raw inference errors across the process boundary
        pipe.send((None, type(exc).__name__))
    finally:
        pipe.close()


def execute(kind, args):
    # A dedicated process bounds malformed media and releases model memory on completion.
    ctx = multiprocessing.get_context("spawn")
    reader, writer = ctx.Pipe(duplex=False)
    process = ctx.Process(target=isolated, args=(writer, kind, args))
    process.start()
    writer.close()
    try:
        if not reader.poll(TIMEOUT):
            return None, "Timeout"
        return reader.recv()
    finally:
        reader.close()
        process.join(1)
        if process.is_alive():
            process.terminate()
            process.join(3)


def finish(lease, result=None, error=None):
    with transaction(write=True, system=True) as db:
        job = db.scalar(
            select(Job)
            .where(
                Job.id == lease.id,
                Job.version == lease.version,
                Job.kind == lease.kind,
                Job.payload["report_id"].as_integer() == lease.report_id,
                Job.status == "running",
            )
            .with_for_update()
        )
        if not job:
            return
        job.updated_at = now()
        job.error = error
        if error:
            job.status = (
                "failed"
                if job.attempts >= MAX_ATTEMPTS or error == "AnalysisDisabled"
                else "pending"
            )
            job.due_at = now(seconds=2**job.attempts)
            return
        report = db.scalar(
            select(Report)
            .where(Report.id == lease.report_id, ~Report.withdrawn)
            .with_for_update()
        )
        if not report or result is None:
            job.status = "discarded"
            return
        data = json.dumps(result, ensure_ascii=False, allow_nan=False)
        if lease.kind == "report":
            newer = db.scalar(
                select(Job.id).where(
                    Job.kind == "report",
                    Job.id > job.id,
                    Job.payload["report_id"].as_integer() == report.id,
                )
            )
            if newer:
                job.status = "discarded"
                return
            report.analysis = data
        else:
            evidence = db.get(Evidence, lease.evidence_id)
            if (
                not evidence
                or evidence.report_id != report.id
                or evidence.expires_at <= now()
            ):
                job.status = "discarded"
                return
            evidence.analysis = data
        job.output = json.dumps(
            {
                "report_id": report.id,
                "evidence_id": lease.evidence_id,
                "version": lease.version,
                "processed_at": now(),
            }
        )
        if result.get("status") == "unavailable":
            job.status = "failed"
            job.error = "Model unavailable"
            return
        job.status = "completed"
        for uid in db.scalars(
            select(User.id).where(
                User.region == report.region, User.role == "operator", User.approved
            )
        ):
            notify(db, uid, "Local analysis ready for review", report_id=report.id)


def run_one(runner=execute):
    lease = claim()
    if not lease:
        return False
    try:
        args = inputs(lease)
        if args is None:
            finish(lease)
        else:
            result, error = runner(lease.kind, args)
            finish(lease, result, error)
    except Exception as exc:  # noqa: BLE001 - save unexpected failures for bounded retry
        finish(lease, error=type(exc).__name__)
    return True


def retention():
    with transaction(write=True, system=True) as db:
        expired = select(Evidence.id).where(Evidence.expires_at <= now())
        objects.discard(db, expired)
        db.execute(
            update(Evidence).where(Evidence.expires_at <= now()).values(analysis=None)
        )
        cutoff = now(days=-30)
        old = db.scalars(
            select(Report.id)
            .where(
                ~Report.withdrawn,
                Report.updated_at < cutoff,
                Report.status.in_(["cancelled", "resolved"]),
            )
            .with_for_update()
        ).all()
        erase(db, old)
        db.execute(delete(Feedback).where(Feedback.created_at < cutoff))
        db.execute(delete(Notification).where(Notification.created_at < cutoff))
        db.execute(delete(Mutation).where(Mutation.created_at < cutoff))


def serve():
    key()
    deadline = 0
    dispatch_at = 0
    logging.basicConfig(level=logging.INFO)
    LOGGER.info("Local analysis worker ready")
    marker = os.getenv("RESQ_WORKER_STOP")
    while not marker or not Path(marker).exists():
        try:
            if time.monotonic() >= dispatch_at:
                from services.api import database, delivery, hub, routine

                with transaction(write=True, system=True) as db:
                    delivery.process(db, now())
                    hub.upkeep(db, now)
                    routine.dispatch(db, now())
                (database.DATA / "worker.heartbeat").write_text(now())
                dispatch_at = time.monotonic() + 5
            if time.monotonic() >= deadline:
                retention()
                deadline = time.monotonic() + 600
                with transaction(write=True, system=True) as db:
                    objects.drain(db)
            if not run_one():
                time.sleep(1)
        except Exception as exc:  # noqa: BLE001 - do not stop unrelated jobs
            LOGGER.error("Worker cycle failed (%s)", type(exc).__name__)
            time.sleep(5)
