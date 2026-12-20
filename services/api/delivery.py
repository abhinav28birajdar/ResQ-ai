"""District drills and user-selected areas. This service has no public warning transport."""

import json
import math
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter
from pydantic import AwareDatetime, Field
from shapely.geometry import Point, shape
from sqlalchemy import delete, or_, select, update

from .common import (
    DB,
    Actor,
    Form,
    Latitude,
    Longitude,
    Region,
    digest,
    fields,
    notify,
    require,
)
from .database import iso, now
from .schema_v1 import User
from .schema_v2 import Device
from .schema_v3 import Bulletin, Delivery, Installation, Subscription

router = APIRouter()


def plus(value, seconds):
    return iso(datetime.fromisoformat(value) + timedelta(seconds=seconds))


def geometry(raw):
    geom = shape(raw)
    if (
        geom.geom_type not in ("Polygon", "MultiPolygon")
        or not geom.is_valid
        or geom.is_empty
        or geom.has_z
    ):
        raise ValueError("Invalid coverage")
    x, y, X, Y = geom.bounds
    if x < -180 or X > 180 or y < -90 or Y > 90 or X - x > 180:
        raise ValueError("Invalid coordinates")
    return geom


def match(b, places, at):
    area = geometry(b.polygon) if b.polygon else None
    reasons = []
    for p in places:
        if p.expires and p.expires <= at:
            continue
        if area is None:
            if p.region == b.region:
                reasons.append(p.tag)
        elif p.point:
            x, y, accuracy = json.loads(p.point)
            point = Point(x, y)
            if (
                accuracy
                and area.boundary.distance(point) * 110000 * math.cos(math.radians(y))
                <= accuracy
            ):
                reasons.append(p.tag + " · nearby, uncertain")
            elif area.covers(point):
                reasons.append(p.tag)
    return sorted(set(reasons))


def eligible(db, i, b, at, places=None):
    if not i or not i.active:
        return []
    user = db.get(User, i.uid)
    if not user or not user.approved or user.deleted or b.org and b.org != user.org_id:
        return []
    if i.device:
        dev = db.get(Device, i.device)
        if not dev or dev.revoked or dev.expires <= at or dev.uid != i.uid:
            return []
    return match(
        b,
        places
        if places is not None
        else db.scalars(select(Subscription).where(Subscription.uid == i.uid)),
        at,
    )


def schedule(db, b, i, at, places=None):
    reasons = eligible(db, i, b, at, places)
    if not reasons or not b.current or b.expires <= at:
        return
    jobs = [
        (
            "cancel"
            if b.cancelled
            else "update"
            if (
                json.loads(b.original)["metadata"]["message_type"] == "Update"
                if b.original
                else b.revision > 1
            )
            else "initial",
            at,
        )
    ]
    if (
        not b.cancelled
        and b.onset
        and plus(b.onset, -3600) > at
        and b.expires > plus(b.onset, -3600)
    ):
        jobs.append(("reminder", plus(b.onset, -3600)))
    for kind, due in jobs:
        identity = digest(f"{b.event}|{b.revision}|{i.uid}|{i.id}|inbox|{kind}")
        prior = db.scalar(select(Delivery).where(Delivery.identity == identity))
        if prior:
            if prior.state == "suppressed" and prior.attempts == 0:
                prior.state = "queued"
                prior.reasons = reasons
            continue
        db.add(
            Delivery(
                installation=i.id,
                uid=i.uid,
                bulletin=b.id,
                identity=identity,
                channel="inbox",
                kind=kind,
                due=due,
                expiry=b.expires,
                state="queued",
                reasons=reasons,
            )
        )


def ingest(db, b, at):
    if b.polygon:
        geometry(b.polygon)
    if not b.region or b.issued > at or b.expires <= at or b.revision < 1:
        raise ValueError("Quarantine invalid or stale bulletin")
    old = db.scalar(
        select(Bulletin)
        .where(Bulletin.event == b.event, Bulletin.current)
        .with_for_update()
    )
    if old:
        if old.revision >= b.revision or old.issued > b.issued:
            return False
        old.current = False
        db.execute(
            update(Delivery)
            .where(Delivery.bulletin == old.id, Delivery.state == "queued")
            .values(state="superseded")
        )
    b.received = at
    db.add(b)
    db.flush()
    audience = select(Subscription.uid)
    if not b.polygon:
        audience = audience.where(Subscription.region == b.region)
    for i in db.scalars(
        select(Installation)
        .where(Installation.active, Installation.uid.in_(audience))
        .execution_options(yield_per=100)
    ):
        schedule(db, b, i, at)
    return True


def process(db, at, limit=200):
    db.execute(delete(Subscription).where(Subscription.expires <= at))
    rows = db.scalars(
        select(Delivery)
        .where(
            Delivery.state == "queued", Delivery.due <= at, Delivery.channel == "inbox"
        )
        .order_by(Delivery.due, Delivery.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    for row in rows:
        b = db.get(Bulletin, row.bulletin)
        if (
            not b.current
            or row.expiry <= at
            or row.kind == "reminder"
            and (b.cancelled or not b.onset or b.onset <= at)
        ):
            row.state = "expired"
            continue
        reasons = eligible(db, db.get(Installation, row.installation), b, at)
        if not reasons:
            row.state = "suppressed"
            continue
        row.reasons = reasons
        row.attempted = at
        row.attempts += 1
        row.state = "available"
        notify(db, row.uid, "Drill · अभ्यास · सराव · " + row.kind)
    return len(rows)


class Place(Form):
    tag: Literal["home", "farm", "work", "family", "current"]
    region: Region
    lat: Latitude | None = None
    lng: Longitude | None = None
    accuracy: float = Field(default=0, ge=0, le=10000)
    captured: AwareDatetime | None = None
    consent: Literal[True]


def installation(db, actor):
    dev = db.info.get("session")
    handle = digest(f"inbox:{actor.id}:{dev.id if dev else 'test'}")
    i = db.scalar(select(Installation).where(Installation.handle == handle))
    if not i:
        i = Installation(
            uid=actor.id,
            handle=handle,
            device=dev.id if dev else None,
            language=actor.language,
        )
        db.add(i)
        db.flush()
    return i


@router.post("/areas")
def follow(body: Place, db: DB, actor: Actor):
    at = now()
    temporary = body.tag == "current"
    require((body.lat is None) == (body.lng is None), "Use both coordinates", 422)
    if temporary:
        require(
            body.lat is not None
            and body.captured
            and plus(at, -300) <= iso(body.captured) <= plus(at, 30),
            "A recent position is required",
            422,
        )
    db.execute(
        delete(Subscription).where(
            Subscription.uid == actor.id, Subscription.tag == body.tag
        )
    )
    p = Subscription(
        uid=actor.id,
        region=body.region,
        tag=body.tag,
        expires=plus(at, 900) if temporary else None,
        point=json.dumps([body.lng, body.lat, body.accuracy])
        if body.lat is not None
        else None,
    )
    db.add(p)
    i = installation(db, actor)
    for b in db.scalars(
        select(Bulletin).where(
            Bulletin.current, Bulletin.expires > at, ~Bulletin.cancelled
        )
    ):
        schedule(db, b, i, at)
    return {"expires": p.expires}


@router.delete("/areas/{tag}")
def unfollow(tag: str, db: DB, actor: Actor):
    db.execute(
        delete(Subscription).where(
            Subscription.uid == actor.id, Subscription.tag == tag
        )
    )
    return {"removed": True}


@router.get("/areas")
def areas(db: DB, actor: Actor):
    return [
        fields(p, "tag region expires")
        for p in db.scalars(
            select(Subscription).where(
                Subscription.uid == actor.id,
                or_(Subscription.expires == None, Subscription.expires > now()),
            )
        )
    ]


@router.get("/regional")
def inbox(db: DB, actor: Actor):
    return [
        {
            **fields(d, "id kind reasons attempted opened acknowledged"),
            **fields(
                b,
                "event revision message region onset expires issued received current cancelled",
            ),
            "lead_minutes": round(
                (
                    datetime.fromisoformat(b.onset)
                    - datetime.fromisoformat(d.attempted)
                ).total_seconds()
                / 60
            )
            if b.onset
            else None,
        }
        for d, b in db.execute(
            select(Delivery, Bulletin)
            .join(Bulletin)
            .where(Delivery.uid == actor.id, Delivery.state == "available")
            .order_by(Delivery.id.desc())
            .limit(80)
        )
    ]


@router.post("/regional/{item}/{state}")
def observe(
    item: int,
    state: Literal["received", "opened", "acknowledged"],
    db: DB,
    actor: Actor,
):
    d = db.get(Delivery, item)
    require(d and d.uid == actor.id and d.state == "available")
    if not getattr(d, state):
        setattr(d, state, now())
    return {"state": state}
