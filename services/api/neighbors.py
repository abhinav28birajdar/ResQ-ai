"""Private two-person check-ins and reviewed, anonymous district listings."""

from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import delete, func, or_, select

from .common import DB, Actor, Form, audit, digest, fields, permit, replay, require
from .database import now
from .schema_v4 import Notice, Pair

router = APIRouter(prefix="/neighbors")


class Invitation(Form):
    code: str = Field(pattern=r"^[a-f0-9]{32}$")
    consent: Literal[True]


class Signal(Form):
    status: Literal["ok", "contact", "close"]


class Listing(Form):
    kind: Literal["need", "offer"]
    category: Literal["water", "bedding", "transport", "food"]


class Decision(Form):
    action: Literal["publish", "decline", "withdraw"]


def participant(uid):
    return or_(Pair.owner == uid, Pair.guest == uid)


def pairs(db, uid):
    return [
        {
            **fields(p, "id expires updated"),
            "connected": p.guest is not None,
            "mine": p.owner_status if p.owner == uid else p.guest_status,
            "other": p.guest_status if p.owner == uid else p.owner_status,
        }
        for p in db.scalars(
            select(Pair)
            .where(participant(uid), Pair.expires > now())
            .order_by(Pair.id.desc())
        )
    ]


def listing(n):
    return fields(n, "id kind category region state expires")


def private_data(db, uid, erase):
    if erase:
        db.execute(delete(Pair).where(participant(uid)))
        db.execute(delete(Notice).where(Notice.uid == uid))
        return
    return {
        "pairs": pairs(db, uid),
        "submitted": [
            listing(n)
            for n in db.scalars(
                select(Notice).where(Notice.uid == uid, Notice.expires > now())
            )
        ],
    }


def expire(db, at):
    for model in (Pair, Notice):
        db.execute(delete(model).where(model.expires <= at))


@router.get("")
def board(db: DB, actor: Actor):
    permit(actor, "citizen", "operator", "admin")
    resident = actor.role == "citizen"
    visible = (
        or_(Notice.uid == actor.id, Notice.state == "published")
        if resident
        else Notice.state.in_(["pending", "published"])
    )
    records = db.scalars(
        select(Notice)
        .where(Notice.region == actor.region, Notice.expires > now(), visible)
        .order_by((Notice.uid == actor.id).desc(), Notice.id.desc())
        .limit(100)
    )
    return {
        "pairs": pairs(db, actor.id) if resident else [],
        "listings": [{**listing(n), "mine": n.uid == actor.id} for n in records],
    }


@router.post("/pair/{action}")
def pair(action: Literal["invite", "join"], body: Invitation, db: DB, actor: Actor):
    permit(actor, "citizen")

    def work():
        at = now()
        require(
            db.scalar(
                select(func.count(Pair.id)).where(
                    participant(actor.id), Pair.expires > at
                )
            )
            < 5,
            "Close an existing invitation first",
            409,
        )
        secret = digest("checkin|" + body.code)
        if action == "invite":
            record = Pair(secret=secret, owner=actor.id, expires=now(hours=1))
            db.add(record)
        else:
            record = db.scalar(
                select(Pair)
                .where(
                    Pair.secret == secret,
                    Pair.expires > at,
                    Pair.owner != actor.id,
                    Pair.guest.is_(None),
                )
                .with_for_update()
            )
            require(record, "Invitation unavailable", 404)
            record.guest = actor.id
            record.expires = now(hours=24)
            record.updated = at
        db.flush()
        return {"id": record.id}

    return replay(db, actor, body, work, mandatory=True)


@router.post("/status/{item}")
def signal(item: int, body: Signal, db: DB, actor: Actor):
    permit(actor, "citizen")

    def work():
        p = db.scalar(
            select(Pair)
            .where(Pair.id == item, participant(actor.id), Pair.expires > now())
            .with_for_update()
        )
        require(p, "Check-in unavailable", 404)
        if body.status == "close":
            db.delete(p)
        else:
            require(p.guest, "Waiting for a participant", 409)
            if actor.id == p.owner:
                p.owner_status = body.status
            else:
                p.guest_status = body.status
            p.updated = now()
        return {"id": item}

    return replay(db, actor, body, work, mandatory=True)


@router.post("/list")
def submit(body: Listing, db: DB, actor: Actor):
    permit(actor, "citizen")

    def work():
        require(
            db.scalar(
                select(func.count(Notice.id)).where(
                    Notice.uid == actor.id, Notice.expires > now()
                )
            )
            < 10,
            "Daily limit reached",
            429,
        )
        n = Notice(
            uid=actor.id,
            region=actor.region,
            kind=body.kind,
            category=body.category,
            expires=now(hours=24),
        )
        db.add(n)
        db.flush()
        audit(db, actor, "submit", "listing:" + str(n.id))
        return {"id": n.id}

    return replay(db, actor, body, work, mandatory=True)


@router.post("/list/{item}")
def review(item: int, body: Decision, db: DB, actor: Actor):
    if body.action == "withdraw":
        permit(actor, "citizen")
    else:
        permit(actor, "operator", "admin")

    def work():
        stmt = select(Notice).where(
            Notice.id == item, Notice.region == actor.region, Notice.expires > now()
        )
        if body.action == "withdraw":
            stmt = stmt.where(Notice.uid == actor.id)
        n = db.scalar(stmt.with_for_update())
        require(n, "Listing unavailable", 404)
        require(
            n.state == "pending"
            or (n.state == "published" and body.action != "publish"),
            "Review changed",
            409,
        )
        n.state = {
            "publish": "published",
            "decline": "declined",
            "withdraw": "withdrawn",
        }[body.action]
        audit(db, actor, body.action, "listing:" + str(n.id))
        return {"id": item}

    return replay(db, actor, body, work, mandatory=True)
