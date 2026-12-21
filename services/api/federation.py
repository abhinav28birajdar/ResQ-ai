"""Optional Firebase and OIDC sign-in. No privileged role is inferred from an identity token."""

import os
from contextlib import contextmanager
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Literal

import jwt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr, StrictBool, field_validator
from sqlalchemy import delete, select

from services.worker.transport import ROUTINE

from .accounts import current, issue
from .common import DB, Actor, Form, Language, Region, digest, require
from .database import iso, now, settings
from .delivery import installation
from .identity import CloudSession
from .schema_v1 import User
from .schema_v2 import Account, Device
from .schema_v3 import Installation

router = APIRouter()


@lru_cache
def firebase():
    import firebase_admin

    project = settings.firebase_project
    require(project, "Identity provider unavailable", 503)
    credential = None
    if os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        from google.auth.credentials import AnonymousCredentials

        require(project.startswith("demo-") and os.getenv("FIRESTORE_EMULATOR_HOST"))
        credential = AnonymousCredentials()
    return firebase_admin.initialize_app(
        credential, options={"projectId": project, "httpTimeout": 6}, name="resq"
    )


def valid_uid(uid):
    return bool(uid and "/" not in uid and uid not in {".", ".."} and len(uid) <= 128)


def active(db, device):
    """Recheck both provider and Firestore access before honoring a cloud session."""
    if device.provider != "firebase":
        return True
    binding = db.get(CloudSession, device.id)
    if not binding:
        return False
    from firebase_admin import auth, firestore

    try:
        app = firebase()
        project, uid = binding.subject.split("|", 1)
        if project != settings.firebase_project or not valid_uid(uid):
            return False
        user = auth.get_user(uid, app=app)
        if (
            user.disabled
            or not user.email_verified
            or (user.tokens_valid_after_timestamp or 0) > binding.authenticated * 1000
        ):
            return False
        rule = (
            firestore.client(app=app)
            .collection("access")
            .document(uid)
            .get(timeout=5, retry=None)
            .to_dict()
        )
        return bool(
            rule
            and rule.get("enabled") is True
            and binding.authenticated > rule["revokedBefore"]
        )
    except auth.UserNotFoundError:
        return False
    except Exception:  # noqa: BLE001 - fail closed without exposing provider responses
        raise HTTPException(503, "Identity provider unavailable") from None


@lru_cache
def oidc_client():
    url = os.environ["RESQ_OIDC_JWKS"]
    require(url.startswith("https://"))
    return jwt.PyJWKClient(url, timeout=5)


class Exchange(Form):
    token: SecretStr
    provider: Literal["firebase", "oidc"]
    native: bool = False
    region: Region


def claims(body, request):
    token = body.token.get_secret_value()
    if body.provider == "firebase":
        from firebase_admin import app_check, auth

        app = firebase()
        if settings.app_check:
            app_check.verify_token(
                request.headers.get("X-Firebase-AppCheck", ""), app=app
            )
        data = auth.verify_id_token(token, app=app, check_revoked=True)
        require(data["aud"] == os.environ["RESQ_FIREBASE_PROJECT"])
        require(valid_uid(data["sub"]), "Invalid Firebase user ID")
    else:
        issuer = os.environ["RESQ_OIDC_ISSUER"]
        require(issuer.startswith("https://"))
        data = jwt.decode(
            token,
            oidc_client().get_signing_key_from_jwt(token).key,
            algorithms=["RS256", "ES256"],
            issuer=issuer,
            audience=os.environ["RESQ_OIDC_CLIENT"],
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
    require(
        data.get("email_verified") is True and data.get("email") and data.get("sub"),
        "Verify email first",
    )
    return data


@router.post("/auth/exchange")
def exchange(body: Exchange, request: Request, response: Response, db: DB):
    try:
        data = claims(body, request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Identity verification failed") from exc
    subject = digest(body.provider + "|" + data["iss"] + "|" + data["sub"])
    a = db.scalar(select(Account).where(Account.subject == subject))
    if a:
        u = db.get(User, a.uid)
    else:
        u = User(
            name=str(data.get("name") or "Resident")[:120],
            role="citizen",
            region=body.region,
            address_key=subject,
            approved=True,
        )
        db.add(u)
        db.flush()
        a = Account(subject=subject, uid=u.id, email=data["email"], verified=True)
        db.add(a)
    require(u.role == "citizen" and u.approved and not u.deleted)
    if body.provider == "firebase":
        from firebase_admin import firestore

        access = (
            firestore.client(app=firebase()).collection("access").document(data["sub"])
        )
        if not access.get().exists:
            access.create({"enabled": True, "revokedBefore": 0})
        rule = access.get().to_dict()
        require(rule["enabled"] and data["auth_time"] > rule["revokedBefore"])
    result = issue(
        db,
        u,
        response,
        "Mobile" if body.native else "Browser",
        body.native,
        body.provider,
    )
    device = db.info["issued"]
    device.expires = min(device.expires, iso(datetime.fromtimestamp(data["exp"], UTC)))
    if body.provider == "firebase":
        db.flush()
        db.execute(
            delete(CloudSession).where(
                CloudSession.device.in_(
                    select(Device.id).where(Device.revoked | (Device.expires <= now()))
                )
            )
        )
        db.add(
            CloudSession(
                device=device.id,
                subject=settings.firebase_project + "|" + data["sub"],
                authenticated=data["auth_time"],
            )
        )
    result["expires"] = device.expires
    return result


class Preferences(Form):
    language: Language
    contrast: StrictBool
    largeText: StrictBool


class SyncRequest(Form):
    consent: StrictBool


class SavePreferences(SyncRequest):
    preferences: Preferences


class RoutineItem(Form):
    day: date
    kind: str

    @field_validator("kind")
    @classmethod
    def routine_only(cls, kind):
        if kind not in ROUTINE:
            raise ValueError("Unsupported routine category")
        return kind


class RoutineInbox(Form):
    items: list[RoutineItem] = Field(max_length=20)


@contextmanager
def cloud_documents(db, actor):
    """Only the authenticated session selects a project and document owner."""
    device = current(db)
    require(
        not settings.hosted
        and settings.firebase_project
        and actor.role == "citizen"
        and not actor.demo
        and device.provider == "firebase"
        and device.uid == actor.id
        and not device.revoked
        and device.expires > now(),
        "Sign in with a Firebase resident account",
    )
    # The Actor dependency has verified provider and Firestore access on this
    # request. Never accept a UID or a Firestore path from a client.
    binding = db.get(CloudSession, device.id)
    require(binding, "Session revoked", 401)
    project, _, uid = binding.subject.partition("|")
    require(
        project == settings.firebase_project and valid_uid(uid), "Invalid session", 401
    )
    from firebase_admin import firestore

    try:
        store = firestore.client(app=firebase())
        preferences = store.collection("preferences").document(uid)
        inbox = (
            store.collection("users")
            .document(uid)
            .collection("inbox")
            .document("routine")
        )
        yield store, preferences, inbox
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - redact document paths, UIDs and provider errors
        raise HTTPException(503, "Cloud sync unavailable") from None


@router.get("/auth/cloud")
def read_cloud(db: DB, actor: Actor):
    with cloud_documents(db, actor) as (_, preferences, inbox):
        prefs = preferences.get(timeout=5, retry=None)
        saved = inbox.get(timeout=5, retry=None)
        return {
            "preferences": Preferences.model_validate(prefs.to_dict())
            if prefs.exists
            else None,
            "inbox": RoutineInbox.model_validate(saved.to_dict())
            if saved.exists
            else None,
        }


@router.post("/auth/cloud/preferences")
def save_preferences(body: SavePreferences, db: DB, actor: Actor):
    require(body.consent, "Confirm saving preferences", 422)
    with cloud_documents(db, actor) as (_, preferences, _):
        preferences.set(body.preferences.model_dump(), timeout=5, retry=None)
    actor.language = body.preferences.language
    return body.preferences


@router.post("/auth/cloud/inbox")
def sync_inbox(body: SyncRequest, db: DB, actor: Actor):
    from .routine import snapshot

    require(body.consent, "Confirm routine inbox sync", 422)
    with cloud_documents(db, actor) as (_, _, inbox):
        data = RoutineInbox.model_validate(snapshot(db, actor, current(db), now()))
        inbox.set(data.model_dump(mode="json"), timeout=5, retry=None)
    return data


@router.delete("/auth/cloud")
def clear_cloud(db: DB, actor: Actor):
    with cloud_documents(db, actor) as (store, preferences, inbox):
        batch = store.batch()
        batch.delete(preferences)
        batch.delete(inbox)
        batch.commit(timeout=5, retry=None)
    return {"cleared": True}


class Registration(Form):
    token: SecretStr
    consent: Literal[True]
    language: Language
    quiet: list[int] = Field(default_factory=list)


@router.post("/routine/register")
def register(body: Registration, db: DB, actor: Actor):
    device = current(db)
    token = body.token.get_secret_value()
    require(
        20 < len(token) < 4096
        and (
            not body.quiet
            or len(body.quiet) == 2
            and all(0 <= h < 24 for h in body.quiet)
        ),
        "Invalid registration",
        422,
    )
    for old in db.scalars(
        select(Installation).where(Installation.token.is_not(None)).with_for_update()
    ):
        if old.token == token and old.device != device.id:
            old.token = None
            old.routine = False
    inst = installation(db, actor)
    inst.token = token
    inst.routine = True
    inst.quiet = body.quiet
    inst.language = body.language
    return {
        "registered": True,
        "installation": inst.handle,
        "delivery": "requires explicit test authorization",
    }


@router.delete("/routine/register")
def unlink(db: DB, actor: Actor):
    inst = installation(db, actor)
    inst.token = None
    inst.routine = False
    return {"removed": True}
