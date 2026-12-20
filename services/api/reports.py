"""Versioned incident decisions. The worker can annotate, never dispatch."""

import hashlib
import io
import json
import math
import wave
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Query, Response, UploadFile
from PIL import Image, UnidentifiedImageError
from pydantic import AwareDatetime, Field
from sqlalchemy import select

from . import objects
from .common import (
    DB,
    Actor,
    Form,
    Hazard,
    Label,
    Latitude,
    Longitude,
    Message,
    Positive,
    audit,
    digest,
    enqueue,
    fields,
    notify,
    permit,
    replay,
    require,
)
from .database import iso, now, scope
from .schema_v1 import (
    Assignment,
    Event,
    Evidence,
    Incident,
    Media,
    Report,
    Review,
    User,
)

router = APIRouter()
CORE = "id client_id hazard description location lat lng accuracy captured_at people needs region receipt review status priority version responder_id linked_id created_at updated_at"
CAP = 5 * 1024 * 1024
PRIORITY = Literal["low", "medium", "high", "critical"]
TERMINAL = {"resolved", "cancelled"}


class ReportInput(Form):
    client_id: Label
    hazard: Hazard
    description: Message
    location: str = Field("", max_length=400)
    lat: Latitude | None = None
    lng: Longitude | None = None
    accuracy: float | None = Field(None, ge=0, le=10**7)
    captured_at: AwareDatetime | None = None
    people: int | None = Field(None, ge=0, le=100000, strict=True)
    needs: list[Label] = Field(default_factory=list, max_length=30)


class Decision(Form):
    action: Literal[
        "acknowledge",
        "prioritize",
        "assign",
        "reassign",
        "link",
        "unlink",
        "keep",
        "flag",
        "correct",
        "resolve",
        "cancel",
        "reopen",
        "note",
        "followup",
        "request_cancel",
        "dispute",
        "accept",
        "handoff",
    ]
    version: Positive
    note: Message
    priority: PRIORITY | None = None
    responder_id: Positive | None = None
    linked_id: Positive | None = None
    location: Label | None = None
    lat: Latitude | None = None
    lng: Longitude | None = None


def scoped(actor):
    permit(actor, "citizen", "operator", "responder")
    stmt = select(Report).where(Report.region == actor.region, ~Report.withdrawn)
    if actor.role == "citizen":
        stmt = stmt.where(Report.uid == actor.id)
    if actor.role == "responder":
        stmt = stmt.where(Report.responder_id == actor.id)
    return stmt


def get_report(db, actor, report_id, lock=False):
    stmt = scoped(actor).where(Report.id == report_id)
    r = db.scalar(stmt.with_for_update() if lock else stmt)
    require(r, "Report unavailable in this workspace", 404)
    return r


def evidence_view(e):
    return {
        **fields(e, "id type expires_at created_at"),
        "analysis": json.loads(e.analysis) if e.analysis else None,
    }


def render(db, actor, reports):
    if not reports:
        return []
    ids = [r.id for r in reports]
    history = defaultdict(list)
    evidence = defaultdict(list)
    for review in db.scalars(
        select(Review).where(Review.report_id.in_(ids)).order_by(Review.version)
    ):
        entry = fields(review, "action note role version created_at")
        if actor.role == "operator":
            state = json.loads(review.snapshot)
            entry["actor_id"] = review.actor_id
            entry["state"] = {
                k: state.get(k)
                for k in ("status", "review", "priority", "responder_id", "linked_id")
            }
            if review.action in {"received", "correct"}:
                entry["location"] = {
                    k: state.get(k)
                    for k in ("location", "lat", "lng", "accuracy", "captured_at")
                }
        if actor.role == "citizen" and review.role != "citizen":
            entry["note"] = ""
        history[review.report_id].append(entry)
    for e in db.scalars(
        select(Evidence)
        .where(Evidence.report_id.in_(ids), Evidence.expires_at > now())
        .order_by(Evidence.id)
    ):
        if actor.role != "citizen" or e.actor_id == actor.id:
            evidence[e.report_id].append(evidence_view(e))
    result = []
    for r in reports:
        row = fields(r, CORE)
        row.update(history=history[r.id], evidence=evidence[r.id], analysis=None)
        if actor.role == "operator":
            row["analysis"] = json.loads(r.analysis) if r.analysis else None
        else:
            row["linked_id"] = None
        result.append(row)
    if actor.role == "operator":
        # Never display a withdrawn peer from an earlier duplicate-analysis result.
        candidates = {
            x["id"]
            for row in result
            for x in (row["analysis"] or {}).get("duplicates", [])
        }
        if candidates:
            active = set(
                db.scalars(
                    scoped(actor)
                    .with_only_columns(Report.id)
                    .where(Report.id.in_(candidates))
                )
            )
            for row in result:
                if row["analysis"] is not None:
                    row["analysis"]["duplicates"] = [
                        d
                        for d in row["analysis"].get("duplicates", [])
                        if d["id"] in active
                    ]
    return result


@router.get("/reports")
def reports(
    db: DB,
    actor: Actor,
    status: Label | None = None,
    hazard: Hazard | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    bbox: Label | None = None,
    limit: int = Query(100, ge=1, le=250),
    offset: int = Query(0, ge=0),
):
    stmt = scoped(actor)
    if status:
        stmt = stmt.where(Report.status == status)
    if hazard:
        stmt = stmt.where(Report.hazard == hazard)
    if since:
        stmt = stmt.where(Report.created_at >= iso(since))
    if until:
        stmt = stmt.where(Report.created_at <= iso(until))
    if bbox:
        try:
            w, s, e, n = map(float, bbox.split(","))
        except ValueError:
            require(False, "Invalid bounding box", 422)
        require(
            -180 <= w <= e <= 180 and -90 <= s <= n <= 90, "Invalid bounding box", 422
        )
        stmt = stmt.where(Report.lng.between(w, e), Report.lat.between(s, n))
    rows = db.scalars(
        stmt.order_by(Report.updated_at.desc(), Report.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return render(db, actor, rows)


@router.get("/reports/{report_id}")
def detail(report_id: int, db: DB, actor: Actor):
    return render(db, actor, [get_report(db, actor, report_id)])[0]


def record(db, actor, r, action, note):
    db.add(
        Review(
            report_id=r.id,
            actor_id=actor.id,
            role=actor.role,
            action=action,
            note=note,
            version=r.version,
            snapshot=json.dumps(fields(r, CORE)),
        )
    )
    audit(
        db,
        actor,
        action,
        f"report:{r.id}",
        version=r.version,
        priority=r.priority,
        status=r.status,
    )
    audience = set(
        db.scalars(
            select(User.id).where(
                User.region == actor.region,
                User.role == "operator",
                User.demo == actor.demo,
                User.approved,
            )
        )
    )
    audience.add(r.uid)
    if r.responder_id:
        audience.add(r.responder_id)
    for uid in audience:
        notify(
            db, uid, f"Drill SOS #{r.id} · {action.replace('_', ' ')}", report_id=r.id
        )
    if action in {"received", "correct", "followup"}:
        r.analysis = None
        enqueue(
            db,
            "report",
            f"report:{r.id}:{r.version}",
            {"report_id": r.id, "region": r.region, "version": r.version},
        )
    db.flush()


def validate_coordinates(body):
    require(
        (body.lat is None) == (body.lng is None),
        "Provide both latitude and longitude",
        422,
    )


@router.post("/reports")
def submit(body: ReportInput, db: DB, actor: Actor):
    permit(actor, "citizen")
    validate_coordinates(body)
    require(
        body.lat is not None or (body.accuracy is None and body.captured_at is None),
        "Location metadata requires coordinates",
        422,
    )
    if body.captured_at:
        require(
            iso(body.captured_at) <= now(minutes=10),
            "Location timestamp is in the future",
            422,
        )

    def create():
        require(not body.client_id.startswith("withdrawn:"), "Reserved client ID", 422)
        existing = db.scalar(
            select(Report).where(
                Report.uid == actor.id,
                Report.client_id.in_(
                    [body.client_id, "withdrawn:" + digest(body.client_id)]
                ),
            )
        )
        if existing:
            require(not existing.withdrawn, "Report withdrawn", 410)
            original = db.scalar(
                select(Review.snapshot).where(
                    Review.report_id == existing.id, Review.version == 1
                )
            )
            expected = body.model_dump()
            expected["captured_at"] = (
                iso(body.captured_at) if body.captured_at else None
            )
            snapshot = json.loads(original)
            require(
                all(snapshot.get(k) == v for k, v in expected.items()),
                "Client ID reused for different content",
                409,
            )
            return {"id": existing.id}
        event = db.scalar(
            select(Event).where(
                Event.region == actor.region, Event.hazard == body.hazard, Event.drill
            )
        )
        r = Report(
            **body.model_dump(exclude={"captured_at"}),
            captured_at=iso(body.captured_at) if body.captured_at else None,
            event_id=event.id,
            uid=actor.id,
            region=actor.region,
        )
        db.add(r)
        db.flush()
        db.add(Incident(report_id=r.id, state="open"))
        record(db, actor, r, "received", "")
        return {"id": r.id}

    return detail(replay(db, actor, body, create)["id"], db, actor)


def update_assignment(db, actor, r, body, incident):
    action = body.action
    current = db.scalar(
        select(Assignment)
        .where(
            Assignment.incident_id == incident.id,
            Assignment.state.in_(["assigned", "accepted"]),
        )
        .with_for_update()
    )
    if action in {"assign", "reassign"}:
        require(
            (action == "assign" and r.status == "acknowledged")
            or (action == "reassign" and r.status in {"assigned", "accepted"}),
            "Acknowledge and review priority before assigning",
            409,
        )
        require(
            r.priority and r.review == "reviewed",
            "Set a reviewed priority before dispatch",
            409,
        )
        require(
            body.responder_id and body.responder_id != r.responder_id,
            "Select a different field team",
            422,
        )
        target = db.scalar(
            select(User)
            .where(
                User.role == "responder",
                User.demo == actor.demo,
                User.id == body.responder_id,
                User.region == actor.region,
                User.approved,
                ~User.deleted,
            )
            .with_for_update()
        )
        require(target, "Field team unavailable", 422)
        if current:
            current.state = "reassigned"
            current.updated_at = now()
            notify(db, current.responder_id, "A drill assignment was transferred")
        db.add(
            Assignment(
                incident_id=incident.id,
                responder_id=target.id,
                dispatcher_id=actor.id,
                state="assigned",
            )
        )
        r.responder_id = target.id
        r.status = "assigned"
        incident.state = "assigned"
    elif action == "accept":
        require(current and r.status == "assigned", "No open assignment", 409)
        current.state = r.status = incident.state = "accepted"
        current.updated_at = now()
    elif action == "handoff":
        require(current and current.responder_id == actor.id, "No open assignment", 409)
        # The scoped query and version check already locked this exact assignment.
        # The transfer revokes the responder's RLS visibility of the updated row.
        scope(db, "system")
        current.state = "handoff"
        current.updated_at = now()
        r.responder_id = None
        r.status = "acknowledged"
        incident.state = "open"
    else:
        if action == "resolve":
            require(
                (actor.role == "operator" and r.status != "received")
                or r.status == "accepted",
                "Review or accept before resolution",
                409,
            )
        incident.state = r.status = "resolved" if action == "resolve" else "cancelled"
        if current:
            current.state = r.status
            current.updated_at = now()


def change(db, actor, r, b):
    a = b.action
    allowed = {
        "citizen": {"followup", "request_cancel", "dispute", "correct"},
        "operator": {
            "acknowledge",
            "prioritize",
            "assign",
            "reassign",
            "link",
            "unlink",
            "keep",
            "flag",
            "correct",
            "resolve",
            "cancel",
            "reopen",
            "note",
        },
        "responder": {"accept", "note", "handoff", "resolve"},
    }
    require(a in allowed[actor.role])
    require(
        r.version == b.version,
        "Stale report. Refresh and review the latest decision.",
        409,
    )
    require(
        r.status not in TERMINAL or a in {"dispute", "reopen", "unlink", "note"},
        "This report is closed",
        409,
    )
    incident = db.scalar(select(Incident).where(Incident.report_id == r.id))
    if a in {"acknowledge", "prioritize"}:
        require(
            (a == "acknowledge") == (r.status == "received"),
            "Review the current status first",
            409,
        )
        require(b.priority, "Select a priority", 422)
        r.priority = b.priority
        r.review = "reviewed"
        if a == "acknowledge":
            r.status = "acknowledged"
    elif a in {"flag", "dispute", "request_cancel"}:
        r.review = {
            "flag": "conflict",
            "dispute": "disputed",
            "request_cancel": "cancellation requested",
        }[a]
    elif a == "correct":
        require(b.location, "Describe the corrected location", 422)
        validate_coordinates(b)
        r.location = b.location
        r.lat, r.lng = b.lat, b.lng
        r.accuracy = r.captured_at = None
        if actor.role == "citizen":
            r.review = "pending"
    elif a in {"assign", "reassign", "accept", "handoff", "resolve", "cancel"}:
        update_assignment(db, actor, r, b, incident)
    elif a == "reopen":
        require(r.status in TERMINAL, "This report is still open", 409)
        r.status = "received"
        r.responder_id = r.priority = None
        r.review = "pending"
        incident.state = "open"
    elif a in {"link", "keep"}:
        require(
            b.linked_id and b.linked_id != r.id, "Compare two distinct reports", 422
        )
        target = get_report(db, actor, b.linked_id, lock=True)
        if a == "link":
            require(
                not target.linked_id
                and not r.linked_id
                and not db.scalar(scoped(actor).where(Report.linked_id == r.id)),
                "Unlink the existing group before changing it",
                409,
            )
            r.linked_id = target.id
        audit(db, actor, "compare", f"report:{r.id}", other=target.id, decision=a)
    elif a == "unlink":
        require(r.linked_id, "No group to unlink", 409)
        r.linked_id = None
    r.version += 1
    r.updated_at = now()
    record(db, actor, r, a, b.note)
    if a == "handoff":
        scope(db, actor.role, actor.id, actor.region, actor.org_id)


@router.post("/reports/{report_id}/actions")
def action(report_id: int, body: Decision, db: DB, actor: Actor):
    def commit():
        row = get_report(db, actor, report_id, lock=True)
        change(db, actor, row, body)
        return {"id": report_id, "version": row.version}

    replay(db, actor, body, commit)
    if body.action == "handoff":
        return {"id": report_id, "status": "acknowledged"}
    return detail(report_id, db, actor)


def media_type(content: bytes):
    if content.startswith(b"RIFF") and content[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(content), "rb") as sound:
                n = sound.getnframes()
                require(
                    0 < n <= 120 * sound.getframerate()
                    and sound.getnchannels() <= 2
                    and len(sound.readframes(n))
                    == n * sound.getnchannels() * sound.getsampwidth(),
                    "Invalid or oversized audio",
                    422,
                )
            return "audio/wav"
        except (wave.Error, EOFError, ValueError, OSError):
            require(False, "Invalid audio", 422)
    if content.startswith(b"OggS") and any(
        codec in content[:256] for codec in (b"OpusHead", b"vorbis")
    ):
        return "audio/ogg"
    if (
        content.startswith(b"\x1aE\xdf\xa3")
        and b"webm" in content[:128]
        and b"A_OPUS" in content[:8192]
    ):
        return "audio/webm"
    if content[4:8] == b"ftyp" and b"mp4a" in content and b"vide" not in content:
        return "audio/mp4"
    try:
        with Image.open(io.BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as im:
            require(
                math.prod(im.size) <= 12_000_000 and getattr(im, "n_frames", 1) == 1,
                "Photo too large or animated",
                422,
            )
            mime = Image.MIME[im.format]
            im.verify()
        with Image.open(io.BytesIO(content)) as im:
            im.load()
        return mime
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        SyntaxError,
        ValueError,
        OSError,
        KeyError,
    ):
        require(False, "Unsupported or corrupt evidence", 422)


@router.post("/reports/{report_id}/media")
def upload(report_id: int, file: UploadFile, db: DB, actor: Actor):
    permit(actor, "citizen", "responder")
    r = get_report(db, actor, report_id, lock=True)
    content = file.file.read(CAP + 1)
    require(0 < len(content) <= CAP, "Empty file or exceeds 5 MiB", 413)
    mime = media_type(content)
    declared = (file.content_type or "").split(";")[0].lower()
    require(
        declared in {"", "application/octet-stream", mime}
        or (mime, declared)
        in {
            ("audio/wav", "audio/x-wav"),
            ("audio/webm", "video/webm"),
            ("audio/mp4", "audio/x-m4a"),
        },
        "Content does not match the file type",
        422,
    )
    fingerprint = digest(f"{actor.id}|" + hashlib.sha256(content).hexdigest())
    prior = db.scalar(
        select(Evidence).where(
            Evidence.report_id == r.id, Evidence.digest == fingerprint
        )
    )
    if prior:
        return evidence_view(prior)
    require(
        r.status not in TERMINAL
        or (r.status == "resolved" and actor.role == "responder")
        or (r.review == "disputed" and actor.role == "citizen"),
        "This report is closed",
        409,
    )
    e = Evidence(
        report_id=r.id,
        actor_id=actor.id,
        digest=fingerprint,
        type=mime,
        expires_at=now(days=7),
    )
    db.add(e)
    db.flush()
    try:
        record = objects.seal(content)
    except objects.STORAGE_ERRORS:
        require(
            False,
            "Storage unavailable. Your report is saved. Retry the attachment.",
            503,
        )
    db.add(Media(evidence_id=e.id, content=record))
    enqueue(
        db,
        "media",
        f"media:{e.id}",
        {"report_id": r.id, "evidence_id": e.id, "region": r.region},
    )
    audit(db, actor, "evidence", f"report:{r.id}", type=mime)
    return evidence_view(e)


@router.get("/media/{evidence_id}")
def download(evidence_id: int, db: DB, actor: Actor):
    e = db.get(Evidence, evidence_id)
    require(e and e.expires_at > now(), "Evidence unavailable", 404)
    get_report(db, actor, e.report_id)
    require(actor.role != "citizen" or e.actor_id == actor.id)
    blob = db.scalar(select(Media.content).where(Media.evidence_id == e.id))
    require(blob, "Evidence unavailable", 404)
    try:
        data = objects.read(blob)
    except objects.STORAGE_ERRORS:
        require(False, "Private attachment unavailable. Retry later.", 503)
    return Response(
        data,
        media_type=e.type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
