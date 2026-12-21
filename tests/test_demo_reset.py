"""Hosted reset tests use a temporary roster and a real in-process worker."""

import os
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Event
from unittest.mock import patch


def test_T30_demo_reset(tmp_path):
    # Preview routes are registered at import. Use a clean process so no test
    # can accidentally select a developer database or privileged credentials.
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("RESQ_", "FIREBASE_", "GOOGLE_", "FIRESTORE_"))
    }
    env.update(
        PYTHONPATH=str(Path(__file__).resolve().parents[1]),
        RESQ_HOSTED="1",
        RESQ_OFFLINE="1",
        RESQ_DATA=str(tmp_path),
        RESQ_ORIGIN="https://testserver",
    )
    subprocess.run([sys.executable, __file__], env=env, check=True, timeout=90)


def check_reset():
    from fastapi.testclient import TestClient

    from services.api import database, migrate, preview
    from services.api.common import digest
    from services.api.main import app
    from services.worker import engine

    assert preview.ENABLED and database.settings.offline
    migrate.migrate()
    a, b, c = (secrets.token_hex() for _ in range(3))
    name = digest(a)
    started, resume = Event(), Event()
    run_one = engine.run_one

    def paused_job(runner):
        entry = preview.active.get(name)
        if entry and database.worker_engine.get() is entry.db:
            started.set()
            assert resume.wait(20)
        return run_one(runner)

    with (
        patch.object(preview, "LIMIT", 2),
        patch.object(engine, "run_one", paused_job),
        TestClient(app, base_url="https://testserver") as client,
    ):

        def request(token, path, method="GET", expected=200):
            result = client.request(
                method,
                "/api/v1/" + path,
                headers={"cookie": "__Host-resq-drill=" + token},
            )
            assert result.status_code == expected, (method, path, result.status_code)
            return result

        try:
            request(a, "demo/report", "POST")
            request(b, "demo/report", "POST")
            request(c, "demo/report", "POST", 503)
            request(a, "demo/reset", expected=405)
            assert len(request(a, "reports").json()) == 1
            assert started.wait(15)
            entry = preview.active[name]
            with preview.browser_database(name, write=True):
                reset = request(a, "demo/reset", "POST")
                assert reset.json() == {"reset": True}
                raw = reset.headers["set-cookie"].lower()
                assert all(
                    k in raw for k in ("max-age=0", "httponly", "secure", "path=/")
                )
                assert request(a, "reports").json() == []
                request(a, "demo/report", "POST", 409)
                assert len(request(b, "reports").json()) == 1
                assert entry.file.exists()
            assert entry.file.exists() and not entry.queued
        finally:
            resume.set()

    # Exiting the lifespan joins the worker, which releases the final lease.
    assert name not in preview.active and not entry.file.exists()
    assert not entry.queued
    with TestClient(app, base_url="https://testserver") as client:
        request(a, "demo/reset", "POST")
        assert request(a, "reports").json() == []
        request(c, "demo/report", "POST")
        assert len(request(c, "reports").json()) == 1
        # A temporary Windows file lock must not restore the prior session.
        with patch.object(Path, "unlink", side_effect=PermissionError):
            request(c, "demo/reset", "POST")
            assert request(c, "reports").json() == []
            request(c, "demo/report", "POST", 409)
        assert len(request(b, "reports").json()) == 1
        request(b, "demo/reset", "POST")
    assert not preview.active and not list(preview.PRIVATE.glob("*.sqlite"))
    database.engine.dispose()


if __name__ == "__main__":
    check_reset()
