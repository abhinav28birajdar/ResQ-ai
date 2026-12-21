"""Routine notifications are never a transport for safety-critical traffic."""

import hashlib
import hmac
import json
import os
import random
import re
import time
from datetime import timedelta

import httpx

ROUTINE = frozenset(
    {
        "daily_weather",
        "weekly_weather",
        "tank_check",
        "water_budget",
        "farm_plan",
        "account_update",
    }
)


def payload(kind, identity):
    if kind not in ROUTINE:
        raise ValueError("Category is not routine")
    if len(identity) != 64 or any(c not in "0123456789abcdef" for c in identity):
        raise ValueError("Opaque reference required")
    return {
        "ref": identity,
        "kind": kind,
        "path": "#water"
        if kind in {"tank_check", "water_budget", "farm_plan"}
        else "#weather"
        if kind.endswith("weather")
        else "#account",
    }


def routine_blockers(env, handle):
    """Static dispatch gates shared by diagnostics, worker and SDK boundary."""
    blocked = []
    project = env.get("RESQ_FIREBASE_PROJECT", "")
    if not project:
        blocked.append("project_missing")
    if project.startswith("demo-") or any(
        env.get(k) for k in ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")
    ):
        blocked.append("emulator")
    if env.get("RESQ_OFFLINE", "0") != "0":
        blocked.append("offline")
    if env.get("RESQ_HOSTED", "0") != "0":
        blocked.append("public_demo")
    if env.get("RESQ_ENV", "development") == "test":
        blocked.append("test_environment")
    if not handle or env.get("RESQ_ROUTINE_TEST_HANDLE") != handle:
        blocked.append("installation_not_selected")
    elif not re.fullmatch("[a-f0-9]{64}", handle):
        blocked.append("invalid_selection")
    return blocked


def routine_send(installation, kind, identity, app):
    data = payload(kind, identity)
    if not installation.active or not installation.routine or not installation.token:
        raise ValueError("No opt-in")
    if routine_blockers(os.environ, installation.handle) or getattr(
        app, "project_id", None
    ) != os.getenv("RESQ_FIREBASE_PROJECT"):
        raise PermissionError("No authorized installation")
    from firebase_admin import messaging

    message = messaging.Message(
        data=data,
        token=installation.token,
        android=messaging.AndroidConfig(ttl=timedelta(minutes=10), priority="normal"),
        apns=messaging.APNSConfig(
            headers={
                "apns-expiration": str(int(time.time()) + 600),
                "apns-push-type": "background",
                "apns-priority": "5",
            },
            payload=messaging.APNSPayload(aps=messaging.Aps(content_available=True)),
        ),
        webpush=messaging.WebpushConfig(headers={"TTL": "600"}),
    )
    return messaging.send(message, app=app)


def sign(key, data):
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def drill(port, key, identity, timeout=1, attempts=3):
    """No hostname, free text, phone number or production destination accepted."""
    if (
        type(port) != int
        or not 1024 <= port <= 65535
        or len(key) < 32
        or len(identity) != 64
    ):
        raise ValueError("Invalid drill configuration")
    data = json.dumps(
        {
            "exercise": True,
            "type": "DRILL · अभ्यास · सराव",
            "id": identity,
            "issued": int(time.time()),
        },
        sort_keys=True,
    ).encode()
    url = f"http://127.0.0.1:{port}/drill"
    with httpx.Client(
        timeout=timeout, trust_env=False, follow_redirects=False
    ) as client:
        for n in range(1, min(5, attempts) + 1):
            try:
                r = client.post(
                    url, content=data, headers={"X-Signature": sign(key, data)}
                )
                r.raise_for_status()
                if hmac.compare_digest(
                    sign(key, r.content), r.headers.get("X-Receipt", "")
                ) and r.json() == {"accepted": identity}:
                    return {"status": "test receiver accepted", "attempts": n}
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(random.uniform(0.01, 0.04) * 2**n)
    return {"status": "external emergency delivery unavailable", "attempts": n}
