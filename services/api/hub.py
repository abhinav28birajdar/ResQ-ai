"""Reviewed district messages and deterministic storage estimates."""

import json
import math
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, Field
from sqlalchemy import delete, select

from .common import (
    DB,
    Actor,
    Form,
    Label,
    Language,
    Message,
    Region,
    audit,
    fields,
    notify,
    permit,
    replay,
    require,
)
from .database import iso, now
from .schema_v1 import User
from .schema_v3 import Plan, Post, Thread

router = APIRouter()
Amount = Annotated[float, Field(ge=0, le=1e10, strict=True)]


class Harvest(Form):
    area: Amount
    rain: Amount
    efficiency: float = Field(ge=0, le=1, strict=True)
    loss: Amount = 0
    capacity: Amount
    fill: Amount
    demand: Amount = 0
    reserve: Amount = 0
    daily_loss: Amount = 0
    shape: Literal["measured", "rectangle", "cylinder"] = "measured"
    length: Amount = 0
    width: Amount = 0
    depth: Amount = 0
    language: Language = "en"
    forecast: list[Amount] = Field(default_factory=list, max_length=7)


@router.post("/water/calculate")
def calculate(body: Harvest):
    b = body
    capacity = b.capacity
    if b.shape != "measured":
        capacity = (
            (b.length * b.width if b.shape == "rectangle" else math.pi * b.width**2)
            * b.depth
            * 1000
        )
    require(
        b.area > 0 and 0 < capacity <= 1e10 and max(b.fill, b.reserve) <= capacity,
        "Check area, capacity, fill and reserve",
        422,
    )

    def estimate(rain, fill):
        gross = b.area * rain
        net = max(0, gross * b.efficiency - b.loss)
        spare = capacity - fill
        stored = min(net, spare)
        total = fill + stored
        available = max(0, total - b.reserve)
        return {
            "rain": rain,
            "gross": gross,
            "collectable": net,
            "spare": spare,
            "stored": stored,
            "overflow": net - stored,
            "total": total,
            "days": available / (b.demand + b.daily_loss) if b.demand else None,
        }

    daily = []
    level = b.fill
    for mm in b.forecast:
        day = estimate(mm, level)
        remaining = max(0, day["total"] - b.daily_loss)
        used = min(b.demand, max(0, remaining - b.reserve))
        level = remaining - used
        daily.append(
            {**day, "used": used, "shortfall": b.demand - used, "closing": level}
        )
    return {
        **estimate(b.rain, b.fill),
        "capacity": capacity,
        "scenarios": [estimate(b.rain * x, b.fill) for x in (0.5, 1, 1.5)],
        "daily": daily,
        "units": "L",
        "language": b.language,
    }


class Profile(Form):
    name: Label
    use: Literal["household", "farm", "community"]
    catchment: Label
    notes: str = Field("", max_length=1200)
    measurements: Harvest
    reminder: AwareDatetime | None = None
    confirmed: Literal[True]


@router.post("/water/plans")
def save(body: Profile, db: DB, actor: Actor):
    permit(actor, "citizen")

    def write():
        calculate(body.measurements)
        reminder = iso(body.reminder) if body.reminder else None
        require(not reminder or reminder > now(), "Select a future reminder", 422)
        p = Plan(uid=actor.id, details=body.model_dump_json(), reminder=reminder)
        db.add(p)
        db.flush()
        return {"id": p.id}

    return replay(db, actor, body, write, mandatory=True)


@router.get("/water/plans")
def plans(db: DB, actor: Actor):
    return [
        {"id": p.id, **json.loads(p.details), "reminder": p.reminder}
        for p in db.scalars(
            select(Plan).where(Plan.uid == actor.id).order_by(Plan.id.desc()).limit(100)
        )
    ]


@router.delete("/water/plans/{item}")
def remove(item: int, db: DB, actor: Actor):
    db.execute(delete(Plan).where(Plan.id == item, Plan.uid == actor.id))
    return {"removed": True}


class Reply(Form):
    text: Message
    language: Language
    confirmed: Literal[True]


class Problem(Reply):
    region: Region | Literal["unmapped"]
    category: Literal[
        "flood",
        "road",
        "shelter",
        "water",
        "irrigation",
        "facility",
        "other",
        "message",
    ]


def audience(db, thread, role):
    return list(
        db.scalars(
            select(User.id).where(
                User.region == thread.region,
                User.role == role,
                User.approved,
                ~User.deleted,
                ~User.demo,
            )
        )
    )


@router.post("/threads")
def create(body: Problem, db: DB, actor: Actor):
    permit(actor, "citizen")

    def write():
        unknown = body.region == "unmapped"
        thread = Thread(
            uid=actor.id,
            region=actor.region if unknown else body.region,
            category=body.category,
            status="unmapped" if unknown else "received",
        )
        db.add(thread)
        db.flush()
        recipients = audience(db, thread, "admin" if unknown else "operator")
        db.add(
            Post(thread=thread.id, uid=actor.id, body=body.text, language=body.language)
        )
        for uid in [actor.id, *recipients]:
            notify(db, uid, f"Drill · Message #{thread.id} received by server")
        audit(db, actor, "open-thread", str(thread.id))
        return {
            "id": thread.id,
            "status": thread.status,
            "team_listed": bool(recipients) and not unknown,
        }

    return replay(db, actor, body, write, mandatory=True)


def visible(actor):
    if actor.role == "citizen":
        return Thread.uid == actor.id
    permit(actor, "operator", "admin")
    region = Thread.region == actor.region
    return region if actor.role == "admin" else region & (Thread.status != "unmapped")


@router.get("/threads")
def threads(db: DB, actor: Actor, before: int | None = None):
    stmt = select(Thread).where(visible(actor)).order_by(Thread.id.desc()).limit(60)
    if before:
        stmt = stmt.where(Thread.id < before)
    return [
        {
            **fields(
                t,
                "id category region status assigned created_at acknowledged escalated",
            ),
            "team_listed": bool(audience(db, t, "operator")) and t.status != "unmapped",
            "posts": [
                {
                    **fields(p, "id created_at language body read uid"),
                    "mine": p.uid == actor.id,
                }
                for p in db.scalars(
                    select(Post).where(Post.thread == t.id).order_by(Post.id)
                )
            ],
        }
        for t in db.scalars(stmt)
    ]


def locked(db, actor, item):
    thread = db.scalar(
        select(Thread).where(Thread.id == item, visible(actor)).with_for_update()
    )
    require(thread, "Thread unavailable", 404)
    return thread


@router.post("/threads/{item}/read")
def read(item: int, db: DB, actor: Actor):
    t = locked(db, actor, item)
    for post in db.scalars(
        select(Post).where(Post.thread == item, Post.uid != actor.id)
    ):
        if (actor.id == t.uid) != (post.uid == t.uid):
            post.read = True
    return {"read": True}


@router.post("/threads/{item}/posts")
def reply(item: int, body: Reply, db: DB, actor: Actor):
    def write():
        t = locked(db, actor, item)
        if actor.role != "citizen":
            t.assigned = actor.id
            t.acknowledged = t.acknowledged or now()
            if t.status == "received":
                t.status = "acknowledged"
            recipients = [t.uid]
        else:
            recipients = (
                [t.assigned]
                if t.assigned
                else audience(db, t, "admin" if t.status == "unmapped" else "operator")
            )
        db.add(Post(thread=item, uid=actor.id, body=body.text, language=body.language))
        for uid in recipients:
            notify(db, uid, f"Drill · New reply on #{item}")
        audit(db, actor, "reply", str(item))
        return {"id": item}

    return replay(db, actor, body, write, mandatory=True)


def upkeep(db, clock):
    from .neighbors import expire

    expire(db, clock())
    for t in db.scalars(
        select(Thread)
        .where(
            Thread.acknowledged.is_(None),
            ~Thread.escalated,
            Thread.created_at <= clock(minutes=-30),
        )
        .limit(100)
        .with_for_update(skip_locked=True)
    ):
        for uid in audience(db, t, "admin"):
            notify(db, uid, f"Unacknowledged drill thread #{t.id}")
        t.escalated = True
    for p in db.scalars(
        select(Plan)
        .where(Plan.reminder <= clock())
        .limit(100)
        .with_for_update(skip_locked=True)
    ):
        from .routine import queue
        from .schema_v3 import Installation

        for i in db.scalars(
            select(Installation).where(
                Installation.uid == p.uid, Installation.active, Installation.routine
            )
        ):
            queue(db, i, "tank_check", str(p.id), clock(), 86400)
        notify(db, p.uid, "Routine water plan check due")
        p.reminder = None
