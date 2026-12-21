"""Run inside the local Firebase emulator suite only. No external identities."""

import os
import secrets
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from firebase_admin import auth, firestore


def main():
    if (
        os.getenv("FIREBASE_AUTH_EMULATOR_HOST") != "127.0.0.1:9099"
        or os.getenv("FIRESTORE_EMULATOR_HOST") != "127.0.0.1:8087"
        or os.getenv("GCLOUD_PROJECT") != "demo-resq"
    ):
        raise RuntimeError("Run through the demo-resq emulators only")
    for name in list(os.environ):
        if name.startswith("RESQ_") or name == "GOOGLE_APPLICATION_CREDENTIALS":
            del os.environ[name]
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
        os.environ.update(
            RESQ_ENV="development",
            RESQ_OFFLINE="1",
            RESQ_DATA=tmp,
            RESQ_FIREBASE_PROJECT="demo-resq",
        )
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from services.api import migrate
        from services.api.federation import firebase
        from services.api.main import app

        cleanup.callback(migrate.engine.dispose)
        migrate.migrate()
        directory = firebase()
        email = uuid4().hex + "@example.org"
        password = secrets.token_urlsafe(24)
        user = auth.create_user(email=email, password=password, app=directory)

        def signin():
            with httpx.Client(trust_env=False, timeout=10) as transport:
                r = transport.post(
                    "http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=demo-resq",
                    json={
                        "email": email,
                        "password": password,
                        "returnSecureToken": True,
                    },
                )
                r.raise_for_status()
                return r.json()["idToken"]

        with TestClient(app, base_url="http://testserver") as client:

            def exchange(token):
                return client.post(
                    "/api/v1/auth/exchange",
                    json={"token": token, "provider": "firebase", "region": "Pune"},
                    headers={"Idempotency-Key": uuid4().hex},
                )

            assert exchange(signin()).status_code == 403
            auth.update_user(user.uid, email_verified=True, app=directory)
            token = signin()
            result = exchange(token)
            assert result.status_code == 200, result.status_code
            assert result.json()["user"]["role"] == "citizen"
            assert client.get("/api/v1/admin").status_code == 403
            assert client.get("/api/v1/reports").status_code == 200
            cloud = "/api/v1/auth/cloud"
            prefs = {"language": "mr", "largeText": True, "contrast": True}
            body = {"preferences": prefs, "consent": True}
            assert client.get(cloud).json() == {"preferences": None, "inbox": None}
            assert (
                client.post(
                    cloud + "/preferences", json={**body, "consent": False}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    cloud + "/preferences", json={**body, "uid": "other"}
                ).status_code
                == 422
            )
            assert client.post(cloud + "/preferences", json=body).json() == prefs
            assert (
                client.post(cloud + "/inbox", json={"consent": False}).status_code
                == 422
            )
            assert client.post(cloud + "/inbox", json={"consent": True}).json() == {
                "items": []
            }
            assert client.get(cloud).json() == {
                "preferences": prefs,
                "inbox": {"items": []},
            }
            assert client.delete(cloud).json() == {"cleared": True}
            assert client.get(cloud).json() == {"preferences": None, "inbox": None}
            access = (
                firestore.client(app=directory).collection("access").document(user.uid)
            )
            access.update({"enabled": False})
            assert client.get(cloud).status_code == 401
            assert client.get("/api/v1/reports").status_code == 401
            assert exchange(token).status_code == 403
            access.update(
                {
                    "enabled": True,
                    "revokedBefore": auth.verify_id_token(token, app=directory)[
                        "auth_time"
                    ],
                }
            )
            assert client.get("/api/v1/reports").status_code == 401
            assert exchange(token).status_code == 403
            access.update({"revokedBefore": 0})
            assert exchange(signin()).status_code == 200
            auth.update_user(user.uid, disabled=True, app=directory)
            assert client.get("/api/v1/reports").status_code == 401
            assert exchange(token).status_code == 401
            for file in Path(tmp).glob("resq.db*"):
                assert token.encode() not in file.read_bytes()
                assert user.uid.encode() not in file.read_bytes()
    print(
        "PASS T28 verified exchange, citizen-only access, Firestore suspension, stale login and disabled account"
    )


if __name__ == "__main__":
    main()
