"""Isolated local API acceptance checks, including real SQLite transactions and media."""

import io
import os
import sqlite3
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event, select, text

from services.api import backup, database, migrate
from services.api.database import now, transaction
from services.api.main import app
from services.api.schema_v1 import (
    Assignment,
    Audit,
    Evidence,
    Incident,
    Job,
    Media,
    Report,
    Review,
)
from services.api.seed import seed
from services.worker.engine import claim, finish, infer, retention, run_one


@pytest.fixture
def api(tmp_path, monkeypatch, request):
    """Bind a private engine before opening any connection or accessing a key."""
    pg = request.node.name.startswith("test_postgis")
    if pg:
        url = os.getenv("RESQ_TEST_POSTGIS")
        if not url:
            pytest.skip("No disposable PostGIS test service configured")
        engine = create_engine(url, hide_parameters=True)
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT current_database()")) == "resq_ci"
            assert not conn.scalar(text("SELECT to_regclass('public.alembic_version')"))
            assert not conn.scalar(
                text(
                    "SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user"
                )
            )
    else:
        engine = create_engine(
            "sqlite:///" + (tmp_path / "resq.db").as_posix(),
            connect_args={"check_same_thread": False},
        )
        event.listen(engine, "connect", database.sqlite_config)
    monkeypatch.setenv("RESQ_ENV", "test")
    monkeypatch.setattr(database, "DATA", tmp_path)
    for module in [database, migrate]:
        monkeypatch.setattr(module, "engine", engine)
        monkeypatch.setattr(module, "SQLITE", not pg)
    database.key.cache_clear()
    migrate.migrate()
    try:
        with TestClient(app) as client:

            def call(
                path,
                user="citizen",
                body=None,
                *,
                status=200,
                key=None,
                region="Pune",
                method=None,
                files=None,
                raw=False,
            ):
                headers = {
                    "x-resq-region": region,
                    "Idempotency-Key": key or uuid4().hex,
                }
                if user:
                    headers["x-resq-user"] = user
                verb = method or ("POST" if body is not None or files else "GET")
                result = client.request(
                    verb, "/api/v1" + path, headers=headers, json=body, files=files
                )
                assert "X-Request-ID" in result.headers
                if status:
                    assert result.status_code == status, (
                        path,
                        result.status_code,
                        result.text,
                    )
                if raw:
                    return result
                return result.json()

            call.client = client
            yield call
    finally:
        engine.dispose()
        database.key.cache_clear()


def sos(cid="one", **kw):
    return {
        "client_id": cid,
        "description": "Two people need water and medical help",
        "hazard": "flood",
        "location": "Field exercise sector",
        "lat": 18.54,
        "lng": 73.89,
        "people": 2,
        **kw,
    }


def action(api, r, a, user="operator", status=200, **extra):
    return api(
        f"/reports/{r['id']}/actions",
        user,
        {"version": r["version"], "action": a, "note": "Exercise review", **extra},
        status=status,
    )


def test_T01_T13_bootstrap_migration_seed_repeat(api):
    assert api("/health", None) == api("/ready", None) == {"status": "ok"}
    assert api.client.get("/openapi.json").json()["info"]["version"] == "1.0"
    assert len(api("/workspace", "operator")["responders"]) == 2
    assert api("/relief", "ngo")["stock"] == []
    first = api("/reports", body=sos())
    seed()
    before = api("/relief", "ngo")
    assert len(before["stock"]) == len(before["movements"]) == 3
    database.engine.dispose()
    migrate.migrate()
    seed()
    assert before == api("/relief", "ngo")
    assert first == api("/reports/1")


def test_T02_receipt_survives_dropped_response_and_rejected_files(api):
    first = api("/reports", body=sos(), key="receipt")
    assert first == api("/reports", body=sos(), key="receipt")
    assert first == api("/reports", body=sos(), key="changed-request-key")
    api("/reports", body=sos(description="changed"), key="receipt", status=409)
    api("/reports", body=sos(description="changed"), status=409)
    api(
        "/reports/1/media",
        files={"file": ("bad.jpg", b"not a jpeg", "image/jpeg")},
        status=422,
    )
    api(
        "/reports/1/media",
        files={"file": ("huge.jpg", bytes(5 * 1024 * 1024 + 1), "image/jpeg")},
        status=413,
    )
    assert [first] == api("/reports")
    assert len(api("/admin", "admin")["jobs"]) == 1


def test_T03_link_dispatch_accept_resolve_and_reconnect(api):
    first = api("/reports", body=sos())
    second = api("/reports", "citizen2", sos("second"))
    assert len(api("/reports?bbox=73,18,74,19&hazard=flood&limit=1", "operator")) == 1
    assert api("/reports?bbox=72,19,73,20", "operator") == []
    assert run_one(lambda k, args: (infer(k, args), None))
    review = api("/reports/1", "operator")
    assert review["analysis"]["duplicates"][0]["id"] == second["id"]
    linked = action(api, first, "link", linked_id=second["id"])
    assert linked["linked_id"] == second["id"]
    action(api, second, "link", linked_id=first["id"], status=409)
    free = action(api, linked, "unlink")
    kept = action(api, free, "keep", linked_id=second["id"])
    r = action(api, kept, "acknowledge", priority="high")
    crew = api("/workspace", "operator")["responders"][0]
    r = action(api, r, "assign", responder_id=crew["id"])
    assert api("/reports", "responder")[0]["status"] == "assigned"
    r = action(api, r, "accept", "responder")
    action(api, r, "resolve", "responder")
    database.engine.dispose()
    final = api("/reports/1")
    assert (
        final["status"] == "resolved"
        and final["receipt"] == "received"
        and final["review"] == "reviewed"
    )
    assert [e["action"] for e in final["history"]][-4:] == [
        "acknowledge",
        "assign",
        "accept",
        "resolve",
    ]
    with api.client.websocket_connect(
        "/api/v1/events?workspace=citizen&region=Pune"
    ) as socket:
        event = socket.receive_json()
        assert (
            event["type"] == "refresh"
            and event["cursor"] == api("/notifications")[0]["id"]
        )
    assert api("/notifications/read", body={}) == {"read": True}
    assert all(n["read"] for n in api("/notifications"))
    assert action(api, final, "reopen")["status"] == "received"


def photo():
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), "green").save(buf, "PNG")
    return buf.getvalue()


def audio():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as sound:
        sound.setparams((1, 2, 16000, 0, "NONE", ""))
        sound.writeframes(bytes(16000))
    return buf.getvalue()


def test_T04_private_scope_and_origin(api):
    r = api("/reports", body=sos())
    api("/reports/1/media", files={"file": ("p.png", photo(), "image/png")})
    for other, code in [
        (None, 403),
        ("citizen2", 404),
        ("responder", 404),
        ("researcher", 403),
        ("ngo", 403),
        ("admin", 403),
    ]:
        api("/reports/1", other, status=code)
        api("/media/1", other, status=code)
    api("/reports/1", "operator", region="Mumbai", status=404)
    api("/media/1", "operator", region="Mumbai", status=404)
    assert api("/reports", "citizen2") == []
    assert api("/media/1", "operator", raw=True).content == photo()
    for path in ("/alerts", "/shelters", "/guidance", "/contacts", "/facilities"):
        output = api(path, None, raw=True).text
        for private in ("18.54", "73.89", r["description"], r["location"]):
            assert private not in output
    assert (
        api.client.post(
            "/api/v1/reports",
            json=sos("bad"),
            headers={"Origin": "https://example.com", "x-resq-user": "citizen"},
        ).status_code
        == 403
    )
    assert (
        api.client.get("/api/v1/reports", headers={"Host": "example.com"}).status_code
        == 400
    )
    assert r["description"].encode() not in (database.DATA / "resq.db").read_bytes()


def demand(api, stock, q=4, accessible=True):
    row = api(
        "/requests",
        "operator",
        {"item": stock["item"], "quantity": q, "org_id": stock["org_id"]},
    )
    assert row["status"] == "pending"
    return api(
        f"/requests/{row['id']}/approve",
        "operator",
        {"accessible": accessible, "note": "Access reviewed"},
    )


def test_T05_race_last_units_and_stale_versions(api):
    stock = api("/stock", "ngo", {"item": "Blankets", "delta": 4, "note": "Pledge"})
    requests = [demand(api, stock), demand(api, stock)]

    def reserve(pair):
        user, request = pair
        return api(
            "/reservations",
            user,
            {
                "stock_id": stock["id"],
                "quantity": 4,
                "note": "Approved",
                "request_id": request["id"],
            },
            raw=True,
            status=None,
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(
            pool.map(reserve, zip(["operator", "operator2"], requests, strict=True))
        ) == [200, 409]
    assert api("/relief", "ngo")["stock"][0]["committed"] == 4
    crew = api("/workspace", "operator")["responders"]
    r = api("/reports", body=sos())
    r = action(api, r, "acknowledge", priority="medium")
    r = action(api, r, "assign", responder_id=crew[0]["id"])
    updated = action(api, r, "note", "operator2")
    action(api, r, "accept", "responder", 409)
    updated = action(api, updated, "reassign", responder_id=crew[1]["id"])
    action(api, r, "accept", "responder", 404)
    assert action(api, updated, "handoff", "responder2")["status"] == "acknowledged"
    assert api("/reports", "responder2") == []


def test_T09_plain_text_sos_with_no_worker_sensors_or_notifications(api):
    submit = {
        "client_id": "without-map",
        "hazard": "cyclone",
        "description": "Need help",
    }
    r = api("/reports", body=submit)
    assert r["status"] == "received" and r["analysis"] is None and r["lat"] is None
    assert api("/admin", "admin")["jobs"][0]["status"] == "pending"
    assert api("/workspace")["notifications"] is False
    assert r["description"] not in api("/notifications", raw=True).text


def test_T10_human_publication_controls_and_local_expiry(api):
    r = api("/reports", body=sos())
    action(api, r, "assign", "citizen", 403, responder_id=5)
    action(api, r, "assign", "operator", 409, responder_id=5)
    body = {
        "hazard": "earthquake",
        "title": "Local exercise",
        "message": "Exercise only",
        "expires_at": now(hours=1),
        "translations": {"hi": "अभ्यास", "mr": "सराव"},
    }
    api("/alerts", "researcher", body, status=403)
    alert = api("/alerts", "operator", body)
    assert alert["status"] == "draft" and api("/alerts", None) == []
    path = f"/alerts/{alert['id']}/actions"
    publish = {"action": "publish", "version": 1, "note": "Reviewed"}
    api(path, "responder", publish, status=403)
    api(path, "operator", publish)
    assert api("/alerts", None)[0]["translations"]["hi"] == "अभ्यास"
    assert api("/alerts", None, region="Mumbai") == []
    assert api("/notifications")[0]["alert_id"] == alert["id"]
    api(path, "operator", publish, status=409)
    api(
        path,
        "operator",
        {
            "action": "correct",
            "version": 2,
            "title": "Corrected",
            "message": "Drill correction",
            "note": "Review",
        },
    )
    assert api("/alerts")[0]["title"] == "Corrected"
    api(path, "operator", {"action": "expire", "version": 3, "note": "Drill complete"})
    assert not api("/alerts") and api("/alerts", "operator")[0]["status"] == "expired"


def test_T11_export_withdraw_and_erase(api):
    api(
        "/workspace",
        body={"language": "mr", "consent": True, "bookmarks": [1]},
        method="PATCH",
    )
    api(
        "/feedback", body={"kind": "feedback", "consent": True, "message": "Drill test"}
    )
    api("/reports", body=sos())
    api("/reports/1/media", files={"file": ("p.png", photo(), "image/png")})
    exported = api("/export")
    assert (
        exported["preferences"]["language"] == "mr"
        and exported["reports"][0]["evidence"]
    )
    api("/workspace", body={"consent": False}, method="PATCH")
    assert not api("/export")["feedback"][0]["consent"]
    assert api("/workspace", method="DELETE") == {"deleted": True}
    assert (
        api("/reports", "operator")
        == api("/notifications")
        == api("/export")["feedback"]
        == []
    )
    api("/media/1", "operator", status=404)
    assert not api("/admin", "admin")["jobs"]


def test_T12_encrypted_restore_into_unused_directory(api, tmp_path):
    api("/reports", body=sos())
    api("/reports/1/media", files={"file": ("p.png", photo(), "image/png")})
    src = tmp_path / "backup.rq"
    assert backup.create(src) == 1
    assert b"SQLite format" not in src.read_bytes()
    dest = tmp_path / "isolated"
    assert backup.restore(src, dest) == 1
    with pytest.raises(FileExistsError):
        backup.restore(src, dest)
    f = Fernet((dest / "secret.key").read_bytes())
    with closing(sqlite3.connect(dest / "resq.db")) as db:
        desc = db.execute("SELECT description FROM reports").fetchone()[0]
        blob = db.execute("SELECT content FROM media").fetchone()[0]
        assert f.decrypt(desc.encode()).decode() == sos()["description"]
        assert f.decrypt(blob) == photo()
    corrupted = tmp_path / "damaged.rq"
    corrupted.write_bytes(src.read_bytes()[:-8])
    with pytest.raises(InvalidTag):
        backup.restore(corrupted, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_T14_selector_membership_without_sign_in(api):
    members = api("/admin", "admin")["members"]
    admin = next(m for m in members if m["role"] == "admin")
    ngo = api("/workspace", "ngo")
    body = {"action": "suspend", "note": "Exercise review"}
    api(f"/admin/members/{admin['id']}", "admin", body, status=403)
    path = f"/admin/members/{ngo['id']}"
    api(path, "admin", body)
    api("/workspace", "ngo", status=403)
    body["action"] = "approve"
    api(path, "ngo", body, status=403)
    api(path, "admin", body)
    assert api("/workspace", "ngo") == ngo


def test_T15_evidence_original_retries_and_retention(api, monkeypatch):
    monkeypatch.setenv("RESQ_VOICE_PYTHON", "missing-optional-interpreter")
    initial = api("/reports", body=sos())
    for data, name, mime in [
        (photo(), "sample.png", "image/png"),
        (audio(), "sample.wav", "audio/wav"),
    ]:
        form = {"file": (name, data, mime)}
        first = api("/reports/1/media", files=form)
        assert first == api("/reports/1/media", files=form)
    assert len(api("/reports/1", "operator")["evidence"]) == 2
    reviewed = action(api, initial, "acknowledge", priority="low")
    lease = claim()
    assert lease.kind == "report"
    finish(lease, error="AnalysisDisabled")
    api(
        f"/admin/jobs/{lease.id}",
        "admin",
        {"action": "retry", "note": "Restarted local analysis"},
    )
    while run_one(lambda k, args: (infer(k, args), None)):
        pass
    record = api("/reports/1", "operator")
    assert record["priority"] == "low" and record["version"] == reviewed["version"]
    assert len(record["evidence"]) == 2 and record["analysis"]["spans"]
    assert record["evidence"][0]["analysis"]["flags"]
    assert record["evidence"][1]["analysis"]["status"] == "unavailable"
    updated = action(api, record, "followup", "citizen")
    assert updated["description"] == initial["description"]
    assert api("/media/2", "operator", raw=True).content == audio()
    with transaction(write=True, system=True) as db:
        assert (
            db.get(Review, 1).snapshot and db.get(Job, lease.id).status == "completed"
        )
        db.get(Evidence, 1).expires_at = now(hours=-1)
    retention()
    api("/media/1", "operator", status=404)
    with transaction(system=True) as db:
        assert db.scalar(select(Media.id).where(Media.evidence_id == 1)) is None


def test_T16_relief_constraints_delivery_reconciliation(api):
    payload = {"item": "Water", "delta": 8, "note": "Incoming pledge"}
    stock = api("/stock", "ngo", payload, key="pledge")
    assert stock == api("/stock", "ngo", payload, key="pledge")
    approved = demand(api, stock)
    blocked = demand(api, stock, q=15, accessible=False)
    assert api("/relief", "ngo2")["requests"] == []
    plan = api("/plan", "ngo")
    assert plan["metrics"]["optimized"]["unmet"] == 15
    before = api("/relief", "ngo")
    commit = {
        "stock_id": stock["id"],
        "request_id": blocked["id"],
        "quantity": 4,
        "note": "Reviewed",
    }
    api("/reservations", "ngo", commit, status=409)
    assert api("/relief", "ngo") == before
    commit["request_id"] = approved["id"]
    api("/reservations", "ngo2", commit, status=404)
    res = api("/reservations", "ngo", commit, key="r")
    assert res == api("/reservations", "ngo", commit, key="r")
    api("/stock", "ngo", {**payload, "delta": -8}, status=409)
    path = f"/reservations/{res['id']}/actions"
    api(path, "ngo", {"action": "deliver", "note": "Handover recorded"})
    api(path, "ngo", {"action": "deliver", "note": "Already done"}, status=409)
    assert api("/stock", "ngo", {**payload, "delta": -1})["quantity"] == 3
    after = api("/relief", "operator")
    assert after["stock"][0]["committed"] == 0
    assert sum(move["delta"] for move in after["movements"]) == 3
    assert sum(req["delivered"] for req in after["requests"]) == 4


def test_postgis_RLS_and_geometry_if_configured(api):
    r = api("/reports", body=sos())
    with transaction() as db:
        database.scope(db, "operator", 0, "Mumbai")
        assert db.scalar(text("SELECT count(*) FROM reports")) == 0
        database.scope(db, "operator", 0, "Pune")
        assert db.scalar(text("SELECT ST_SRID(geom) FROM reports")) == 4326
        assert db.scalar(text("SELECT ST_X(geom) FROM reports")) == 73.89
    r = action(api, r, "acknowledge", priority="high")
    crew = api("/workspace", "operator")["responders"][0]
    r = action(api, r, "assign", responder_id=crew["id"])
    assert action(api, r, "handoff", "responder")["status"] == "acknowledged"
    assert api("/reports", "responder") == []


def test_T11_redaction_history_and_inflight_worker_isolation(api):
    original = api("/reports", body=sos())
    old = claim()
    corrected = action(api, original, "correct", "citizen", location="Updated zone")
    assert "location" not in corrected["history"][0]
    review = api("/reports/1", "operator")
    assert review["history"][0]["location"]["location"] == original["location"]
    assert review["history"][1]["location"]["location"] == "Updated zone"
    reviewed = action(api, corrected, "acknowledge", priority="medium")
    crew = api("/workspace", "operator")["responders"][0]
    assigned = action(api, reviewed, "assign", responder_id=crew["id"])
    assert assigned["history"][-1]["state"]["responder_id"] == crew["id"]
    suspend = {"action": "suspend", "note": "Reassignment needed"}
    api(f"/admin/members/{crew['id']}", "admin", suspend, status=409)
    api("/workspace", method="DELETE")
    api("/reports", body=sos(), status=410)
    with transaction(system=True) as db:
        assert db.get(Report, 1).client_id.startswith("withdrawn:")
        assert db.get(Review, 1).snapshot == "{}"
        assert db.get(Assignment, 1).state == db.get(Incident, 1).state == "withdrawn"
    api("/reports", body=sos("replacement"))
    replacement = claim()
    finish(old, result={"model": "stale"})
    with transaction(system=True) as db:
        assert db.get(Job, replacement.id).status == "running"
    finish(replacement, result={"model": "current"})
    assert api("/reports", "operator")[0]["analysis"]["model"] == "current"


def test_T10_moderation_regions_review_and_closure(api):
    place = {
        "name": "Exercise hall",
        "location": "Drill sector",
        "lat": 19,
        "lng": 73,
        "verified": False,
    }
    pending = api("/shelters", "admin", place)
    assert api("/shelters", None) == []
    api("/shelters", "admin", {**place, "verified": True, "id": pending["id"]})
    assert api("/shelters", None)[0]["capacity"] is None
    assert api("/shelters", None, region="Mumbai") == []
    comment = api("/feedback", body={"kind": "abuse", "message": "Example issue"})
    path = f"/admin/feedback/{comment['id']}"
    decision = {"action": "close", "note": "Resolved at review"}
    api(path, "admin", decision, region="Mumbai", status=404)
    api(path, "admin", decision)
    info = api("/admin", "admin")
    assert info["feedback"][0]["status"] == "closed"
    assert info["audit"][0]["changes"]["note"] == decision["note"]
    with transaction(system=True) as db:
        assert "note" not in db.get(Audit, info["audit"][0]["id"]).changes


def test_T15_optional_isolated_speech_pipeline(api):
    from pathlib import Path

    if os.getenv("RESQ_TEST_SYNTHETIC_VOICE") != "1":
        pytest.skip("Enable only with the synthetic exercise sentence")
    content = Path(".local/speech-test.wav").read_bytes()
    api("/reports", body=sos())
    api("/reports/1/media", files={"file": ("synthetic.wav", content, "audio/wav")})
    assert run_one() and run_one()
    report = api("/reports/1", "operator")
    result = report["evidence"][0]["analysis"]
    assert report["analysis"]["model"] and report["priority"] is None
    assert result is not None, api("/admin", "admin")["jobs"]
    assert result["status"] == "ok"
    assert "three people need food near the river" in result["transcript"].lower()
    assert api("/media/1", "operator", raw=True).content == content
