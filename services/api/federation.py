"""Optional Firebase and OIDC sign-in. No privileged role is inferred from an identity token."""

import os
from datetime import UTC, datetime
from functools import lru_cache
from typing import Literal

import jwt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr
from sqlalchemy import select

from .accounts import current, issue
from .common import DB, Actor, Form, Language, Region, digest, require
from .database import iso
from .delivery import installation
from .schema_v1 import User
from .schema_v2 import Account
from .schema_v3 import Installation

router = APIRouter()


@lru_cache
def firebase():
    import firebase_admin

    project = os.environ["RESQ_FIREBASE_PROJECT"]
    require(not os.getenv("FIREBASE_AUTH_EMULATOR_HOST") or project.startswith("demo-"))
    return firebase_admin.initialize_app(options={"projectId": project}, name="resq")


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
        if os.getenv("RESQ_APP_CHECK") == "required":
            app_check.verify_token(
                request.headers.get("X-Firebase-AppCheck", ""), app=app
            )
        data = auth.verify_id_token(token, app=app, check_revoked=True)
        require(data["aud"] == os.environ["RESQ_FIREBASE_PROJECT"])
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
    result["expires"] = device.expires
    return result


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
