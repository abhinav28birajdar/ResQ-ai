"""Regional exercise preferences, drill alerts, source controls and moderation."""

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, Field
from sqlalchemy import delete, func, select, update

from .common import (
    DB,
    Actor,
    Area,
    Form,
    Hazard,
    Label,
    Language,
    Latitude,
    Longitude,
    Message,
    OptionalActor,
    Positive,
    audit,
    audit_view,
    digest,
    fields,
    notify,
    permit,
    replay,
    require,
)
from .database import iso, now, scope
from .reports import render, scoped
from .schema_v1 import (
    Alert,
    AlertRevision,
    Assignment,
    Audit,
    Consent,
    Evidence,
    Feedback,
    Incident,
    Job,
    Mutation,
    Notification,
    Organization,
    Report,
    Review,
    Shelter,
    Source,
    SupplyRequest,
    User,
)

router = APIRouter()
SHELTER = "id name region location lat lng capacity verified updated_at"
ALERT = "id hazard title message translations region expires_at status version created_at updated_at"
FEEDBACK = "id kind message status consent created_at"


def organizations(db, actor):
    stmt = select(Organization).where(Organization.region == actor.region)
    if actor.role == "ngo":
        stmt = stmt.where(Organization.id == actor.org_id)
    return [fields(o, "id name") for o in db.scalars(stmt.order_by(Organization.id))]


@router.get("/workspace")
def workspace(db: DB, actor: Actor):
    teams = (
        select(User)
        .where(
            User.role == "responder",
            User.demo == actor.demo,
            User.region == actor.region,
            User.approved,
            ~User.deleted,
        )
        .order_by(User.id)
    )
    return {
        **fields(
            actor, "id name role region language consent notifications bookmarks org_id"
        ),
        "responders": [fields(user, "id name") for user in db.scalars(teams)]
        if actor.role in {"operator", "responder"}
        else [],
        "organizations": organizations(db, actor)
        if actor.role in {"operator", "responder", "ngo", "admin"}
        else [],
    }


class Preferences(Form):
    language: Language | None = None
    consent: bool | None = None
    notifications: bool | None = None
    bookmarks: list[Positive] | None = Field(None, max_length=200)


@router.patch("/workspace")
def preferences(body: Preferences, db: DB, actor: Actor):
    def save():
        changes = body.model_dump(exclude_none=True)
        if body.consent is not None:
            db.add(Consent(uid=actor.id, granted=body.consent))
            if not body.consent:
                db.execute(
                    update(Feedback)
                    .where(Feedback.actor_id == actor.id)
                    .values(consent=False)
                )
        for k, v in changes.items():
            setattr(actor, k, v)
        audit(db, actor, "preferences", "workspace", keys=list(changes))
        return {}

    replay(db, actor, body, save)
    return workspace(db, actor)


class Comment(Form):
    kind: Literal["feedback", "abuse"]
    message: Message
    consent: bool = False


@router.post("/feedback")
def feedback(body: Comment, db: DB, actor: Actor):
    def save():
        item = Feedback(actor_id=actor.id, **body.model_dump())
        db.add(item)
        db.flush()
        audit(db, actor, "feedback", f"feedback:{item.id}")
        return {"id": item.id, "status": "pending"}

    return replay(db, actor, body, save)


@router.get("/notifications")
def notifications(
    db: DB,
    actor: Actor,
    limit: int = Query(100, gt=0, le=500),
    after: int = Query(0, ge=0),
):
    stmt = (
        select(Notification)
        .where(Notification.uid == actor.id, Notification.id > after)
        .order_by(Notification.id.desc())
        .limit(limit)
    )
    return [
        fields(row, "id created_at message read report_id alert_id")
        for row in db.scalars(stmt)
    ]


@router.post("/notifications/read")
def mark(db: DB, actor: Actor):
    def save():
        db.execute(
            update(Notification)
            .where(Notification.uid == actor.id, ~Notification.read)
            .values(read=True)
        )
        return {"read": True}

    return replay(db, actor, Form(), save)


def private_records(db, actor, erase=False):
    from .delivery import inbox
    from .hub import plans, threads
    from .neighbors import private_data
    from .routine import Schedule
    from .routine import preferences as timing
    from .schema_v2 import Device
    from .schema_v3 import Delivery, Installation, Plan, Post, Subscription, Thread

    if not erase:
        return {
            "neighbors": private_data(db, actor.id, False),
            "routine": timing(db, actor),
            "threads": threads(db, actor),
            "plans": plans(db, actor),
            "inbox": inbox(db, actor),
            "areas": [
                fields(p, "tag region expires point")
                for p in db.scalars(
                    select(Subscription).where(Subscription.uid == actor.id)
                )
            ],
        }
    private_data(db, actor.id, True)
    db.execute(
        delete(Post).where(
            Post.thread.in_(select(Thread.id).where(Thread.uid == actor.id))
        )
    )
    for model in (Schedule, Thread, Plan, Subscription, Delivery, Installation, Device):
        db.execute(delete(model).where(model.uid == actor.id))


@router.get("/export")
def export(db: DB, actor: Actor):
    permit(actor, "citizen")
    return {
        "exported_at": now(),
        "extension": private_records(db, actor),
        "drill": True,
        "preferences": workspace(db, actor),
        "reports": render(db, actor, db.scalars(scoped(actor)).all()),
        "feedback": [
            fields(row, FEEDBACK)
            for row in db.scalars(select(Feedback).where(Feedback.actor_id == actor.id))
        ],
        "consents": [
            fields(row, "created_at purpose granted")
            for row in db.scalars(select(Consent).where(Consent.uid == actor.id))
        ],
    }


def erase(db, ids):
    if not ids:
        return
    # Only operate on previously scoped IDs. Remove derivative evidence and retained snapshots.
    scope(db, "system")
    matched = Report.id.in_(ids)
    incident_ids = select(Incident.id).where(Incident.report_id.in_(ids))
    db.execute(
        update(Assignment)
        .where(
            Assignment.incident_id.in_(incident_ids),
            Assignment.state.in_(["assigned", "accepted"]),
        )
        .values(state="withdrawn", updated_at=now())
    )
    db.execute(
        update(Incident).where(Incident.report_id.in_(ids)).values(state="withdrawn")
    )
    # Existing commitments remain human-controlled. Detach their record of the citizen.
    db.execute(
        update(SupplyRequest)
        .where(SupplyRequest.report_id.in_(ids))
        .values(report_id=None)
    )
    for report in db.scalars(select(Report).where(matched)):
        report.client_id = "withdrawn:" + digest(report.client_id)
        if report.responder_id and report.status not in {"cancelled", "resolved"}:
            notify(
                db, report.responder_id, "An assigned drill report has been withdrawn"
            )
    db.execute(delete(Job).where(Job.payload["report_id"].as_integer().in_(ids)))
    from .objects import discard

    discard(db, select(Evidence.id).where(Evidence.report_id.in_(ids)))
    db.execute(delete(Evidence).where(Evidence.report_id.in_(ids)))
    db.execute(
        update(Review).where(Review.report_id.in_(ids)).values(note="", snapshot="{}")
    )
    db.execute(
        update(Report)
        .where(Report.linked_id.in_(ids))
        .values(linked_id=None, version=Report.version + 1, updated_at=now())
    )
    db.execute(
        update(Report)
        .where(matched)
        .values(
            status="withdrawn",
            description="",
            location="",
            people=None,
            needs=[],
            lat=None,
            lng=None,
            accuracy=None,
            captured_at=None,
            withdrawn=True,
            analysis=None,
            linked_id=None,
            responder_id=None,
            updated_at=now(),
        )
    )
    db.execute(delete(Notification).where(Notification.report_id.in_(ids)))


@router.delete("/workspace")
def remove_data(db: DB, actor: Actor):
    permit(actor, "citizen")
    ids = db.scalars(scoped(actor).with_only_columns(Report.id).with_for_update()).all()
    erase(db, ids)
    for model, col in (
        (Consent, Consent.uid),
        (Mutation, Mutation.uid),
        (Notification, Notification.uid),
        (Feedback, Feedback.actor_id),
    ):
        db.execute(delete(model).where(col == actor.id))
    private_records(db, actor, True)
    actor.language = "en"
    actor.bookmarks = []
    actor.notifications = actor.consent = False
    if not actor.demo:
        from .accounts import member, revoke

        account = member(db, actor.id)
        revoke(db, actor.id)
        if account:
            db.delete(account)
        actor.deleted = True
        actor.name = "Deleted"
        actor.address_key = digest("deleted:" + str(actor.id))
    audit(db, actor, "withdraw", "workspace", count=len(ids))
    return {"deleted": True}


class Place(Form):
    id: Positive | None = None
    name: Label
    location: Label
    lat: Latitude
    lng: Longitude
    capacity: int | None = Field(None, ge=0, le=10**6)
    verified: bool


@router.get("/shelters")
def shelters(db: DB, actor: OptionalActor, region: Area = "Pune"):
    stmt = select(Shelter).where(Shelter.region == region)
    if not actor or actor.role not in {"admin", "operator"}:
        stmt = stmt.where(Shelter.verified)
    return [fields(place, SHELTER) for place in db.scalars(stmt.order_by(Shelter.name))]


@router.post("/shelters")
def save_shelter(body: Place, db: DB, actor: Actor):
    permit(actor, "admin")

    def save():
        if body.id:
            place = db.scalar(
                select(Shelter)
                .where(Shelter.id == body.id, Shelter.region == actor.region)
                .with_for_update()
            )
            require(place, "Shelter unavailable", 404)
        else:
            place = Shelter(region=actor.region)
            db.add(place)
        for k, v in body.model_dump(exclude={"id"}).items():
            setattr(place, k, v)
        place.updated_at = now()
        db.flush()
        audit(db, actor, "facility", f"shelter:{place.id}", verified=place.verified)
        return fields(place, SHELTER)

    return replay(db, actor, body, save)


class AlertDraft(Form):
    hazard: Hazard
    title: Label
    message: Message
    translations: dict[Language, Message] = Field(default_factory=dict)
    expires_at: AwareDatetime


class AlertAction(Form):
    version: Positive
    action: Literal["publish", "correct", "cancel", "expire"]
    note: Message
    title: Label | None = None
    message: Message | None = None
    translations: dict[Language, Message] | None = None
    expires_at: AwareDatetime | None = None


def alert_view(row):
    info = fields(row, ALERT)
    if row.status in {"published", "draft"} and row.expires_at <= now():
        info["status"] = "expired"
    return info


@router.get("/alerts")
def alerts(db: DB, actor: OptionalActor, region: Area = "Pune"):
    stmt = select(Alert).where(Alert.region == region)
    if not actor or actor.role != "operator":
        stmt = stmt.where(Alert.status == "published", Alert.expires_at > now())
    return [
        alert_view(row)
        for row in db.scalars(
            stmt.order_by(Alert.updated_at.desc(), Alert.id.desc()).limit(250)
        )
    ]


def snapshot(db, actor, item, action, note):
    db.flush()
    info = alert_view(item)
    db.add(
        AlertRevision(alert_id=item.id, actor_id=actor.id, snapshot=info, action=action)
    )
    audit(db, actor, action, f"alert:{item.id}", version=item.version, note=note)
    return info


@router.post("/alerts")
def draft(body: AlertDraft, db: DB, actor: Actor):
    permit(actor, "operator")

    def save():
        require(iso(body.expires_at) > now(), "Set an expiry in the future", 422)
        item = Alert(
            region=actor.region,
            actor_id=actor.id,
            **body.model_dump(exclude={"expires_at"}),
            expires_at=iso(body.expires_at),
        )
        db.add(item)
        return snapshot(db, actor, item, "draft", "")

    return replay(db, actor, body, save)


@router.post("/alerts/{item_id}/actions")
def alter(item_id: int, body: AlertAction, db: DB, actor: Actor):
    permit(actor, "operator")

    def save():
        item = db.scalar(
            select(Alert)
            .where(Alert.id == item_id, Alert.region == actor.region)
            .with_for_update()
        )
        require(item, "Alert unavailable", 404)
        require(
            item.version == body.version, "Stale alert. Review the latest version.", 409
        )
        status = alert_view(item)["status"]
        require(status in {"draft", "published"}, "Alert is no longer active", 409)
        a = body.action
        if a == "publish":
            require(status == "draft", "Only a draft can be published", 409)
            item.status = "published"
        elif a == "correct":
            require(status == "published", "Review before issuing a correction", 409)
            require(
                body.title and body.message,
                "Enter the corrected title and message",
                422,
            )
            item.title, item.message = body.title, body.message
            item.translations = body.translations or {}
            if body.expires_at:
                require(
                    iso(body.expires_at) > now(), "Expiry must be in the future", 422
                )
                item.expires_at = iso(body.expires_at)
        elif a == "cancel":
            item.status = "cancelled"
        else:
            item.status = "expired"
            item.expires_at = now()
        item.version += 1
        item.updated_at = now()
        if status == "published" or a == "publish":
            verb = {
                "publish": "published",
                "correct": "corrected",
                "cancel": "cancelled",
                "expire": "expired",
            }[a]
            from .delivery import Bulletin, ingest

            if a != "expire":
                ingest(
                    db,
                    Bulletin(
                        event=f"district:{item.id}",
                        revision=item.version - 1,
                        region=item.region,
                        message=item.title + " · " + item.message,
                        issued=item.updated_at,
                        expires=item.expires_at,
                        cancelled=a == "cancel",
                    ),
                    now(),
                )
            else:
                db.execute(
                    update(Bulletin)
                    .where(Bulletin.event == f"district:{item.id}")
                    .values(current=False)
                )
            for uid in db.scalars(
                select(User.id).where(
                    User.region == item.region, User.approved, ~User.deleted, User.demo
                )
            ):
                notify(db, uid, f"Regional drill alert {verb}", alert_id=item.id)
        return snapshot(db, actor, item, a, body.note)

    return replay(db, actor, body, save)


class AdminAction(Form):
    action: Literal["retry", "close", "approve", "suspend", "enable", "disable"]
    note: Message


@router.get("/admin")
def admin(db: DB, actor: Actor):
    permit(actor, "admin")
    users = select(User).where(
        User.region == actor.region, User.demo == actor.demo, ~User.deleted
    )
    comments = select(Feedback).where(
        Feedback.actor_id.in_(users.with_only_columns(User.id))
    )
    jobs = select(Job).where(Job.payload["region"].as_string() == actor.region)

    def feed(stmt, model, names):
        return [
            fields(item, names)
            for item in db.scalars(stmt.order_by(model.id.desc()).limit(200))
        ]

    return {
        "audit": [
            audit_view(entry)
            for entry in db.scalars(
                select(Audit)
                .where(Audit.region == actor.region)
                .order_by(Audit.id.desc())
                .limit(200)
            )
        ],
        "notifications": [
            {"role": role, "read": read, "count": count}
            for role, read, count in db.execute(
                select(User.role, Notification.read, func.count(Notification.id))
                .join(Notification, Notification.uid == User.id)
                .where(User.region == actor.region)
                .group_by(User.role, Notification.read)
            )
        ],
        "jobs": feed(jobs, Job, "id kind status attempts error updated_at"),
        "feedback": feed(comments, Feedback, FEEDBACK),
        "members": feed(users, User, "id name role approved"),
        "sources": feed(select(Source), Source, "id name status updated_at"),
    }


@router.post("/admin/{kind}/{item_id}")
def moderate(
    kind: Literal["jobs", "feedback", "members", "sources"],
    item_id: int,
    body: AdminAction,
    db: DB,
    actor: Actor,
):
    permit(actor, "admin")

    def save():
        action = body.action
        require(
            action
            in {
                "jobs": {"retry"},
                "feedback": {"close"},
                "members": {"approve", "suspend"},
                "sources": {"enable", "disable"},
            }[kind],
            "Invalid moderation action",
            422,
        )
        if kind == "jobs":
            job = db.scalar(
                select(Job)
                .where(
                    Job.id == item_id, Job.payload["region"].as_string() == actor.region
                )
                .with_for_update()
            )
            require(job, "Job unavailable", 404)
            require(job.status == "failed", "Only failed jobs can be retried", 409)
            job.status = "pending"
            job.error = None
            job.attempts = 0
            job.due_at = job.updated_at = now()
            job.version += 1
        elif kind == "feedback":
            item = db.scalar(
                select(Feedback)
                .join(User, User.id == Feedback.actor_id)
                .where(Feedback.id == item_id, User.region == actor.region)
            )
            require(item, "Feedback unavailable", 404)
            item.status = "closed"
        elif kind == "members":
            member = db.scalar(
                select(User)
                .where(
                    User.id == item_id,
                    User.region == actor.region,
                    User.demo == actor.demo,
                )
                .with_for_update()
            )
            require(
                member
                and member.role not in {"admin", "citizen"}
                and member.id != actor.id
            )
            if action == "suspend" and member.role == "responder":
                scope(db, "system")
                active = db.scalar(
                    select(Report.id)
                    .where(
                        Report.responder_id == member.id,
                        Report.region == actor.region,
                        Report.status.in_(["assigned", "accepted"]),
                    )
                    .limit(1)
                )
                scope(db, actor.role, actor.id, actor.region, actor.org_id)
                require(
                    not active,
                    "Reassign active incidents before suspending this team",
                    409,
                )
            member.approved = action == "approve"
            if not member.demo:
                from .accounts import revoke

                revoke(db, member.id)
        else:
            source = db.get(Source, item_id)
            require(source, "Source unavailable", 404)
            source.status = "enabled" if action == "enable" else "disabled"
            source.updated_at = now()
        audit(db, actor, action, f"{kind}:{item_id}", note=body.note)
        return {"updated": True}

    return replay(db, actor, body, save)
