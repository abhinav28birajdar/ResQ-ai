"""Scheduled routine weather summaries with explicit resident consent."""

import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import Boolean, Column, ForeignKey, Integer, and_, or_, select, update
from sqlalchemy.orm import DeclarativeBase
from starlette.concurrency import run_in_threadpool

from services.intelligence import feeds
from services.regions import REGIONS
from services.worker.transport import ROUTINE, payload, routine_send

from .common import DB, Actor, Form, digest, fields, notify, require
from .database import now, settings, transaction
from .delivery import installation, plus
from .schema_v1 import User, field
from .schema_v2 import Device
from .schema_v3 import Delivery, Installation

router = APIRouter()
IST = timezone(timedelta(hours=5, minutes=30))
log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class Schedule(Base):
    __tablename__ = "routine_preferences"
    uid = Column(Integer, ForeignKey(User.id), primary_key=True)
    daily = field(Boolean, False)
    weekly = field(Boolean, False)
    hour = field(Integer, 8)
    quiet_start = field(Integer, 22)
    quiet_end = field(Integer, 7)


class Timing(Form):
    daily: bool
    weekly: bool
    hour: int = Field(8, ge=0, le=23)
    quiet_start: int = Field(22, ge=0, le=23)
    quiet_end: int = Field(7, ge=0, le=23)


def quiet(start, end, hour):
    return start <= hour < end if start <= end else hour >= start or hour < end


@router.get("/routine")
def preferences(db: DB, actor: Actor):
    row = db.get(Schedule, actor.id)
    return (
        fields(row, "daily weekly hour quiet_start quiet_end")
        if row
        else Timing(daily=False, weekly=False).model_dump()
    )


@router.post("/routine")
def configure(body: Timing, db: DB, actor: Actor):
    require(
        not (body.daily or body.weekly)
        or not quiet(body.quiet_start, body.quiet_end, body.hour),
        "Choose a time outside quiet hours",
        422,
    )
    db.merge(Schedule(uid=actor.id, **body.model_dump()))
    installation(db, actor)
    return body.model_dump()


def queue(db, i, kind, period, at, ttl=3600):
    key = digest(f"routine|{i.uid}|{i.id}|{kind}|{period}")
    payload(kind, key)
    if not (i.active and i.token and i.routine):
        return
    if db.scalar(select(Delivery.id).where(Delivery.identity == key)):
        return
    db.add(
        Delivery(
            identity=key,
            installation=i.id,
            uid=i.uid,
            kind=kind,
            channel="routine",
            due=at,
            expiry=plus(at, ttl),
            reasons=["opt-in"],
        )
    )


def withdraw(db, inst):
    """End outstanding consent without erasing earlier provider results."""
    inst.token = None
    inst.routine = False
    at = now()
    affected = update(Delivery).where(
        Delivery.installation == inst.id,
        Delivery.channel == "routine",
    )
    db.execute(affected.where(Delivery.state == "queued").values(state="suppressed"))
    db.execute(
        affected.where(
            Delivery.state == "provider accepted", Delivery.expiry > at
        ).values(expiry=at)
    )


def summaries(db, weather, at):
    local = datetime.fromisoformat(at).astimezone(IST)
    for pref, user in db.execute(
        select(Schedule, User)
        .join(User)
        .where(User.approved, ~User.deleted, Schedule.hour == local.hour)
        .with_for_update(skip_locked=True)
    ):
        forecast = weather.get(user.region)
        if (
            not forecast
            or forecast.get("window") == "UTC"
            or forecast["source"]["status"] != "fresh"
            or not forecast["daily"]
        ):
            continue
        if quiet(pref.quiet_start, pref.quiet_end, local.hour):
            continue
        for kind, enabled, n in (
            ("daily_weather", pref.daily, 1),
            ("weekly_weather", pref.weekly and local.weekday() == 0, 7),
        ):
            if not enabled or len(forecast["daily"]) < n:
                continue
            days = forecast["daily"][:n]
            if days[0]["date"] != local.date().isoformat():
                continue
            key = digest(f"summary|{user.id}|{kind}|{days[0]['date']}")
            if db.scalar(select(Delivery.id).where(Delivery.identity == key)):
                continue
            installs = list(
                db.scalars(
                    select(Installation).where(
                        Installation.uid == user.id, Installation.active
                    )
                )
            )
            if not installs:
                continue
            rain = sum(d["rain_mm"] for d in days)
            title = {
                "en": "Rain forecast",
                "hi": "वर्षा पूर्वानुमान",
                "mr": "पावसाचा अंदाज",
            }[user.language]
            notify(
                db,
                user.id,
                f"{title} · {user.region} · {days[0]['date']} – {days[-1]['date']} · {rain:.1f} mm · Open-Meteo",
            )
            db.add(
                Delivery(
                    identity=key,
                    installation=installs[0].id,
                    uid=user.id,
                    kind=kind,
                    channel="summary",
                    state="available",
                    attempted=at,
                    due=at,
                    expiry=plus(at, 86400),
                    reasons=["opt-in"],
                )
            )
            for i in installs:
                queue(db, i, kind, days[0]["date"], at)


def record(weather):
    with transaction(write=True, system=True) as db:
        summaries(db, weather, now())


async def collect():
    interval = settings.poll_seconds
    while True:
        try:
            weather = {}
            for region in REGIONS:
                weather[region] = (await feeds.latest(region, "en"))["weather"]
            await run_in_threadpool(record, weather)
        except Exception as exc:  # noqa: BLE001 - retain previous public cache
            log.warning("Regional collection deferred (%s)", type(exc).__name__)
        await asyncio.sleep(interval)


def dispatch(db, at, sender=None):
    local = datetime.fromisoformat(at).astimezone(IST)
    for d in db.scalars(
        select(Delivery)
        .where(
            Delivery.channel == "routine",
            Delivery.state == "queued",
            Delivery.due <= at,
        )
        .order_by(Delivery.due)
        .limit(20)
        .with_for_update(skip_locked=True)
    ):
        if d.expiry <= at:
            d.state = "expired"
            continue
        i = db.get(Installation, d.installation)
        user = db.get(User, d.uid)
        device = db.get(Device, i.device) if i and i.device else None
        pref = db.get(Schedule, d.uid)
        if (
            d.kind not in ROUTINE
            or d.bulletin is not None
            or not i
            or not i.active
            or not i.token
            or not i.routine
            or i.uid != d.uid
            or not user
            or user.deleted
            or not user.approved
            or not device
            or device.revoked
            or device.uid != d.uid
            or device.expires <= at
            or (
                d.kind in {"weekly_weather", "daily_weather"}
                and (not pref or not getattr(pref, d.kind.split("_")[0]))
            )
        ):
            d.state = "suppressed"
            continue
        if (i.quiet and quiet(*i.quiet, local.hour)) or (
            pref and quiet(pref.quiet_start, pref.quiet_end, local.hour)
        ):
            d.due = plus(at, 300)
            continue
        if not sender and (
            os.getenv("RESQ_ROUTINE_TEST_HANDLE") != i.handle
            or not os.getenv("RESQ_FIREBASE_PROJECT")
            or settings.hosted
        ):
            d.state = "unavailable"
            continue
        d.attempts += 1
        d.attempted = at
        try:
            if sender:
                sender(i, d.kind, d.identity)
            else:
                from .federation import active, firebase

                if not active(db, device):
                    d.state = "suppressed"
                    continue
                routine_send(i, d.kind, d.identity, firebase())
            d.state = "provider accepted"
        except Exception as exc:  # noqa: BLE001 - do not retain private provider errors
            if type(exc).__name__ == "UnregisteredError":
                d.state = "invalid token"
                withdraw(db, i)
            elif d.attempts >= 4:
                d.state = "failed"
            else:
                d.due = plus(at, 2**d.attempts * 10 + random.randint(1, 8))


def snapshot(db, actor, device, at):
    """Only opted-in, current routine categories and their Indian calendar days.

    Exclude all bulletin rows, text, delivery identifiers, locations and tokens.
    Account summaries need no push registration. Provider events are specific to
    the current opted-in installation and never imply device acknowledgment.
    """
    pref = db.get(Schedule, actor.id)
    rows = db.execute(
        select(Delivery.kind, Delivery.due)
        .join(Installation, Delivery.installation == Installation.id)
        .where(
            Delivery.uid == actor.id,
            Installation.uid == actor.id,
            Delivery.bulletin.is_(None),
            Delivery.kind.in_(ROUTINE),
            Delivery.due <= at,
            Delivery.expiry > at,
            or_(
                and_(
                    Delivery.channel == "summary",
                    Delivery.kind.in_(("daily_weather", "weekly_weather")),
                    Delivery.state == "available",
                ),
                and_(
                    Delivery.channel == "routine",
                    Delivery.state == "provider accepted",
                    Installation.device == device.id,
                    Installation.active,
                    Installation.routine,
                    Installation.token.is_not(None),
                ),
            ),
        )
        .order_by(Delivery.due.desc(), Delivery.id.desc())
        .limit(100)
    )
    items = []
    for kind, due in rows:
        if kind in {"daily_weather", "weekly_weather"} and not (
            pref and getattr(pref, kind.split("_")[0])
        ):
            continue
        day = datetime.fromisoformat(due).astimezone(IST).date().isoformat()
        item = {"day": day, "kind": kind}
        if item not in items:
            items.append(item)
        if len(items) == 20:
            break
    return {"items": items}


def local_deliveries(db, actor):
    session = db.info.get("session")
    return (
        select(Delivery)
        .join(Installation, Delivery.installation == Installation.id)
        .where(
            Delivery.uid == actor.id,
            Delivery.channel == "routine",
            Delivery.kind.in_(ROUTINE),
            Delivery.bulletin.is_(None),
            Installation.uid == actor.id,
            Installation.device == session.id if session else False,
            Installation.active,
        )
    )


@router.get("/routine/history")
def history(db: DB, actor: Actor):
    return [
        fields(d, "identity kind state attempted received opened acknowledged")
        for d in db.scalars(
            local_deliveries(db, actor).order_by(Delivery.id.desc()).limit(40)
        )
    ]


@router.post("/routine/{identity}/observe")
def seen(identity: str, db: DB, actor: Actor):
    at = now()
    d = db.scalar(
        local_deliveries(db, actor)
        .where(
            Delivery.identity == identity,
            Delivery.state == "provider accepted",
            Delivery.expiry > at,
            Delivery.due <= at,
            Installation.routine,
            Installation.token.is_not(None),
        )
        .with_for_update()
    )
    require(d)
    d.received = d.received or at
    return {"kind": d.kind}
