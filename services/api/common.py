"""Shared local workspace selectors and transactional write helpers."""

import hashlib
import hmac
import json
import os
from typing import Annotated, Literal

from cryptography.fernet import Fernet
from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from services.regions import Region

from .database import LOCAL, key, scope, transaction
from .schema_v1 import Audit, Job, Mutation, Notification, User


class Form(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


Language = Literal["en", "hi", "mr"]
Hazard = Literal[
    "flood",
    "earthquake",
    "landslide",
    "cyclone",
    "wildfire",
    "heat",
    "drought",
    "storm",
]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Message = Annotated[str, Field(min_length=1, max_length=2400)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Positive = Annotated[int, Field(gt=0, le=10**8, strict=True)]
Area = Annotated[Region, Header(alias="x-resq-region")]


def get_db(request: Request):
    from contextlib import nullcontext

    from . import preview

    write = request.method not in ("GET", "HEAD")
    token = request.cookies.get("__Host-resq-drill")
    manager = (
        preview.browser_database(digest(token), write)
        if token and preview.ENABLED
        else nullcontext(None)
    )
    require(not preview.ENABLED or token or not write, "Open the demo in a browser")
    with manager as engine, transaction(write=write, bind=engine) as db:
        db.info["key"] = request.headers.get("Idempotency-Key")
        db.info["path"] = request.url.path
        yield db


DB = Annotated[Session, Depends(get_db, scope="function")]


def require(ok, message="Access denied", status=403):
    if not ok:
        raise HTTPException(status, message)


def digest(value):
    return hmac.new(key(), value.encode(), hashlib.sha256).hexdigest()


def workspace_key(region, selector):
    return digest(f"drill|{region}|{selector}")


def resolve(db, region, selector, write=False):
    require(LOCAL and selector and len(selector) < 20, "Select a local workspace")
    stmt = select(User).where(
        User.address_key == workspace_key(region, selector),
        User.demo,
        User.region == region,
    )
    if write:
        stmt = stmt.with_for_update()
    user = db.scalar(stmt)
    require(user and user.approved and not user.deleted, "Workspace unavailable")
    scope(db, user.role, user.id, user.region, user.org_id)
    return user


def selected(
    request: Request,
    db: DB,
    region: Area = "Pune",
    selector: Annotated[str | None, Header(alias="x-resq-user")] = None,
):
    from . import preview
    from .accounts import authenticate

    if preview.ENABLED:
        return resolve(db, region, "citizen", request.method not in ("GET", "HEAD"))
    actor = authenticate(db, request, request.method not in ("GET", "HEAD"))
    if actor:
        return actor
    if selector and os.getenv("RESQ_ENV") == "test":
        return resolve(db, region, selector, request.method not in ("GET", "HEAD"))


OptionalActor = Annotated[User | None, Depends(selected, scope="function")]


def required(actor: OptionalActor):
    require(actor, "Sign in to access this workspace")
    return actor


Actor = Annotated[User, Depends(required, scope="function")]


def permit(actor, *roles):
    require(actor.role in roles)


def fields(obj, names):
    return {name: getattr(obj, name) for name in names.split()}


def audit(db, actor, action, target, **changes):
    if "note" in changes:
        changes["private_note"] = (
            Fernet(key()).encrypt(changes.pop("note").encode()).decode()
        )
    db.add(
        Audit(
            actor_id=actor.id,
            role=actor.role,
            region=actor.region,
            action=action,
            target=target,
            changes=changes,
        )
    )


def audit_view(row):
    changes = dict(row.changes)
    if "private_note" in changes:
        changes["note"] = (
            Fernet(key()).decrypt(changes.pop("private_note").encode()).decode()
        )
    return {
        **fields(row, "id created_at role actor_id action target"),
        "changes": changes,
    }


def notify(db, actor_id, message, **refs):
    db.add(Notification(uid=actor_id, message=message, **refs))


def enqueue(db, kind, token, payload, depends_on=None):
    job = Job(kind=kind, token=token, payload=payload, depends_on=depends_on)
    db.add(job)
    db.flush()
    return job.id


def replay(db, actor, form, work, *, mandatory=False):
    nonce = db.info.get("key")
    if not nonce:
        require(not mandatory, "Idempotency-Key required", 422)
        return work()
    require(len(nonce) <= 150 and nonce.isprintable(), "Invalid idempotency key", 422)
    fingerprint = digest(
        db.info["path"]
        + "|"
        + actor.role
        + "|"
        + actor.region
        + "|"
        + str(actor.org_id)
        + "|"
        + form.model_dump_json()
    )
    record = db.scalar(
        select(Mutation).where(Mutation.uid == actor.id, Mutation.nonce == nonce)
    )
    if record:
        require(
            record.fingerprint == fingerprint,
            "This key was already used for a different request",
            409,
        )
        return json.loads(record.result)
    result = work()
    db.add(
        Mutation(
            uid=actor.id,
            nonce=nonce,
            fingerprint=fingerprint,
            result=json.dumps(result),
        )
    )
    return result
