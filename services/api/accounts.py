"""Opaque, revocable sessions and explicitly reviewed staff membership."""

import os
import secrets
import time
from typing import Literal

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import EmailStr, Field, SecretStr
from sqlalchemy import select, update

from . import database
from .common import (
    DB,
    Actor,
    Form,
    Label,
    Region,
    audit,
    digest,
    fields,
    permit,
    require,
)
from .database import now, scope
from .schema_v1 import Organization, User
from .schema_v2 import Account, Device

router = APIRouter(prefix="/auth")
hasher = PasswordHasher(memory_cost=32768, time_cost=3, parallelism=1)
DUMMY = hasher.hash(secrets.token_hex(24))
COOKIE = "resq_session"


def member(db, uid):
    return db.scalar(select(Account).where(Account.uid == uid).with_for_update())


def lookup(db, email):
    return db.scalar(
        select(Account)
        .join(User)
        .where(User.address_key == digest("email:" + email.casefold()), ~User.deleted)
        .with_for_update()
    )


def revoke(db, uid):
    from .schema_v3 import Installation

    db.execute(
        update(Installation)
        .where(Installation.uid == uid)
        .values(active=False, token=None)
    )
    db.execute(update(Device).where(Device.uid == uid).values(revoked=True))


def authenticate(db, request, write=False):
    auth = request.headers.get("authorization")
    token = auth.removeprefix("Bearer ") if auth else request.cookies.get(COOKIE)
    if not token:
        return None
    query = select(Device).where(
        Device.signature == digest(token), ~Device.revoked, Device.expires > now()
    )
    dev = db.scalar(query)
    require(dev, "Sign in again", 401)
    if dev.provider == "firebase":
        from .federation import active

        require(active(db, dev), "Session revoked", 401)
    user = db.get(User, dev.uid, with_for_update=write)
    require(
        user and user.approved and not user.deleted and not user.demo,
        "Membership suspended",
    )
    if write:
        require(db.scalar(query.with_for_update()), "Session revoked", 401)
    expected = request.headers.get("x-resq-account")
    require(
        not expected or expected == str(user.id),
        "Session changed. Reload this page.",
        409,
    )
    db.info["session"] = dev
    scope(db, user.role, user.id, user.region, user.org_id)
    return user


def profile(user):
    return fields(user, "id name region role language")


def issue(db, user, response, label, native, provider="local"):
    require(user.approved and not user.deleted and not user.demo)
    ttl = 3600 if user.role != "citizen" or provider != "local" else 43200
    secret = secrets.token_urlsafe(40)
    dev = Device(
        uid=user.id,
        signature=digest(secret),
        label=label,
        provider=provider,
        expires=now(seconds=ttl),
    )
    db.add(dev)
    db.info["issued"] = dev
    audit(db, user, "login", "account", provider=provider)
    if not native:
        response.set_cookie(
            COOKIE,
            secret,
            max_age=ttl,
            httponly=True,
            secure=database.ORIGIN.startswith("https://") or not database.LOCAL,
            samesite="strict",
        )
    return {
        "user": profile(user),
        "expires": dev.expires,
        **({"token": secret} if native else {}),
    }


class Address(Form):
    email: EmailStr


class Register(Address):
    name: Label
    region: Region
    password: SecretStr


class Login(Address):
    password: SecretStr
    otp: str = Field("", max_length=8)
    device: Label = "Browser"
    native: bool = False


class Redeem(Form):
    code: SecretStr
    password: SecretStr | None = None


def password(raw):
    s = raw.get_secret_value()
    require(12 <= len(s) <= 256, "Use 12 to 256 characters", 422)
    return hasher.hash(s)


def send(a, purpose):
    require(
        database.LOCAL and not os.getenv("RESQ_HOSTED"),
        "Local mailbox unavailable",
        503,
    )
    code = secrets.token_urlsafe(24)
    a.challenge = digest(code)
    a.deadline = now(minutes=15)
    a.purpose = purpose
    box = database.DATA / "mail"
    box.mkdir(mode=0o700, exist_ok=True)
    for f in box.glob("*.txt"):
        if f.stat().st_mtime < time.time() - 900:
            f.unlink(missing_ok=True)
    with open(
        os.open(
            box / (str(a.uid) + "-" + purpose + ".txt"),
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        ),
        "w",
    ) as out:
        out.write(code)


@router.post("/register")
def register(body: Register, db: DB):
    secret = password(body.password)
    if not lookup(db, body.email):
        u = User(
            address_key=digest("email:" + body.email.casefold()),
            name=body.name,
            region=body.region,
            role="citizen",
            approved=True,
        )
        db.add(u)
        db.flush()
        a = Account(uid=u.id, email=body.email, password=secret)
        db.add(a)
        send(a, "verify")
    return {"accepted": True}


@router.post("/recover")
def recover(body: Address, db: DB):
    a = lookup(db, body.email)
    if a and a.password:
        send(a, "reset" if a.verified else "verify")
    return {"accepted": True}


@router.post("/redeem")
def redeem(body: Redeem, db: DB):
    a = db.scalar(
        select(Account)
        .where(
            Account.challenge == digest(body.code.get_secret_value()),
            Account.deadline > now(),
        )
        .with_for_update()
    )
    require(a, "Invalid or expired code", 400)
    if a.purpose == "reset":
        require(body.password, "A new password is required", 422)
        a.password = password(body.password)
        revoke(db, a.uid)
    else:
        a.verified = True
    a.challenge = a.deadline = a.purpose = a.locked_until = None
    a.failures = 0
    return {"accepted": True}


def verify_otp(a, otp):
    step = int(time.time() // 30)
    if step <= a.last_step or not pyotp.TOTP(a.totp).verify(otp, for_time=step * 30):
        return False
    a.last_step = step
    return True


@router.post("/login")
def login(body: Login, db: DB, response: Response):
    a = lookup(db, body.email)
    if a and a.locked_until and a.locked_until > now():
        raise HTTPException(429, "Wait five minutes before trying again")
    try:
        valid = hasher.verify(
            a.password if a and a.password else DUMMY, body.password.get_secret_value()
        )
    except VerifyMismatchError:
        valid = False
    if not (
        valid
        and a
        and a.password
        and a.verified
        and (not a.enrolled or verify_otp(a, body.otp))
    ):
        if a:
            a.failures += 1
            if a.failures >= 6:
                a.locked_until = now(minutes=5)
                a.failures = 0
        return JSONResponse(
            {"detail": "Check verification, password and authenticator code"},
            status_code=401,
        )
    u = db.get(User, a.uid)
    require(a.enrolled or u.role == "citizen", "Staff must enroll an authenticator")
    a.failures = 0
    return issue(db, u, response, body.device, body.native)


def current(db):
    device = db.info.get("session")
    require(device, "Account required", 401)
    return device


@router.get("/me")
def me(request: Request, response: Response, db: DB):
    try:
        user = authenticate(db, request)
    except HTTPException as exc:
        if exc.status_code not in (401, 403):
            raise
        user = None
        response.delete_cookie(COOKIE)
    return {
        "user": profile(user) if user else None,
        "test": os.getenv("RESQ_ENV") == "test",
        "hosted": os.getenv("RESQ_HOSTED") == "1",
        "firebase": bool(os.getenv("RESQ_FIREBASE_PROJECT")),
    }


@router.get("/devices")
def devices(db: DB, actor: Actor):
    dev = current(db)
    a = member(db, actor.id)
    return {
        "enrolled": a.enrolled,
        "requested": a.requested,
        "provider": dev.provider,
        "devices": [
            {**fields(d, "id label expires created_at"), "current": dev.id == d.id}
            for d in db.scalars(
                select(Device).where(
                    Device.uid == actor.id, ~Device.revoked, Device.expires > now()
                )
            )
        ],
    }


@router.delete("/devices/{device}")
def disconnect(device: int, db: DB, actor: Actor):
    d = db.get(Device, device)
    require(d and d.uid == actor.id)
    d.revoked = True
    from .schema_v3 import Installation

    db.execute(
        update(Installation)
        .where(Installation.device == d.id)
        .values(active=False, token=None)
    )
    audit(db, actor, "revoke", str(device))
    return {"revoked": True}


@router.post("/logout")
def logout(db: DB, actor: Actor, response: Response):
    device = current(db)
    device.revoked = True
    from .schema_v3 import Installation

    db.execute(
        update(Installation)
        .where(Installation.device == device.id)
        .values(active=False, token=None)
    )
    response.delete_cookie(COOKIE)
    return {"revoked": True}


@router.post("/enroll")
def enroll(db: DB, actor: Actor):
    a = member(db, actor.id)
    require(
        current(db).refreshed >= now(minutes=-5) and a.password and not a.enrolled,
        "Sign in again with a local account first",
    )
    a.totp = pyotp.random_base32()
    return {"secret": a.totp}


class Confirm(Form):
    otp: str = Field(pattern=r"^\d{6}$")


@router.post("/confirm")
def confirm(body: Confirm, db: DB, actor: Actor):
    a = member(db, actor.id)
    require(
        a.totp and not a.enrolled and verify_otp(a, body.otp),
        "Invalid authenticator code",
    )
    a.enrolled = True
    db.execute(
        update(Device)
        .where(Device.uid == actor.id, Device.id != current(db).id)
        .values(revoked=True)
    )
    return {"enrolled": True}


class RequestRole(Form):
    role: Literal["operator", "responder", "ngo", "researcher"]


@router.post("/request")
def request_access(body: RequestRole, db: DB, actor: Actor):
    permit(actor, "citizen")
    a = member(db, actor.id)
    require(a and a.enrolled, "Enroll an authenticator first")
    a.requested = body.role
    audit(db, actor, "request", body.role)
    return {"pending": True}


@router.get("/applications")
def applications(db: DB, actor: Actor):
    permit(actor, "admin")
    current(db)
    return [
        {**fields(u, "id name"), "role": a.requested}
        for u, a in db.execute(
            select(User, Account)
            .join(Account)
            .where(
                User.region == actor.region,
                ~User.deleted,
                Account.verified,
                Account.enrolled,
                Account.requested.is_not(None),
            )
        )
    ]


class Decision(RequestRole):
    approve: bool
    org_id: int | None = None


@router.post("/applications/{uid}")
def approve(uid: int, body: Decision, db: DB, actor: Actor):
    permit(actor, "admin")
    require(current(db).refreshed >= now(minutes=-10), "Sign in again before approval")
    u = db.get(User, uid, with_for_update=True)
    a = member(db, uid)
    require(
        actor.id != uid
        and u
        and u.region == actor.region
        and not u.deleted
        and u.role == "citizen"
        and a
        and a.verified
        and a.enrolled
        and a.requested == body.role
    )
    if body.approve:
        if body.role == "ngo":
            org = db.get(Organization, body.org_id) if body.org_id else None
            require(org and org.region == actor.region)
            u.org_id = org.id
        u.role = body.role
        revoke(db, u.id)
    audit(
        db,
        actor,
        "approve" if body.approve else "decline",
        str(uid),
        granted_role=a.requested,
    )
    a.requested = None
    return {"approved": body.approve}


def bootstrap(db, uid):
    from .schema_v1 import Jurisdiction

    user = db.get(User, uid, with_for_update=True)
    a = member(db, uid)
    require(
        user
        and user.approved
        and not user.deleted
        and a
        and a.verified
        and a.enrolled
        and user.role == "citizen"
    )
    db.get(Jurisdiction, user.region, with_for_update=True)
    require(
        not db.scalar(
            select(User.id).where(
                User.region == user.region, ~User.demo, User.role == "admin"
            )
        ),
        "District already bootstrapped",
    )
    user.role = "admin"
    audit(db, user, "host-bootstrap", str(uid))
    revoke(db, uid)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("verified_account_number", type=int)
    with database.transaction(write=True) as db:
        bootstrap(db, parser.parse_args().verified_account_number)
