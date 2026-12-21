"""Exercise three private sessions against a temporary database and local mailboxes."""

import json
import os
import secrets
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for var in list(os.environ):
    if var.startswith(("RESQ_", "FIREBASE_", "GOOGLE_")):
        del os.environ[var]
with tempfile.TemporaryDirectory() as tmp, ExitStack() as clean:
    os.environ.update(RESQ_ENV="development", RESQ_OFFLINE="1", RESQ_DATA=tmp)
    from fastapi.testclient import TestClient

    from services.api import migrate
    from services.api.database import now, transaction
    from services.api.delivery import ingest, plus, process
    from services.api.main import app
    from services.api.schema_v3 import Bulletin
    from services.regions import CENTRES

    clean.callback(migrate.engine.dispose)
    migrate.migrate()
    clients = {}

    def call(who, path, body=None, method=None, expected=200):
        c, district = clients[who]
        r = c.request(
            method or ("GET" if body is None else "POST"),
            "/api/v1" + path,
            json=body,
            headers={"x-resq-region": district, "Idempotency-Key": uuid4().hex},
        )
        assert r.status_code == expected, (path, r.status_code)
        return r.json()

    for who, district in [
        ("resident", "Nagpur"),
        ("visitor", "Mumbai"),
        ("outside", "Pune"),
    ]:
        clients[who] = (clean.enter_context(TestClient(app)), district)
        params = {"email": who + "@example.org", "password": secrets.token_urlsafe(20)}
        call(
            who,
            "/auth/register",
            dict(**params, region=district, name="Exercise " + who),
        )
        verify = max(
            (Path(tmp) / "mail").glob("*verify.txt"), key=lambda p: p.stat().st_mtime_ns
        ).read_text()
        call(who, "/auth/redeem", {"code": verify})
        assert call(who, "/auth/login", params)["user"]["role"] == "citizen"
        call(
            who,
            "/areas",
            {
                "tag": "home",
                "region": district,
                "consent": True,
                "lat": CENTRES[district][0],
                "lng": CENTRES[district][1],
            },
        )
    call(
        "resident",
        "/areas",
        {
            "tag": "farm",
            "region": "Nagpur",
            "consent": True,
            "lat": 21.16,
            "lng": 79.10,
        },
    )

    def publish(rev):
        t = now()

        def bulletin():
            return Bulletin(
                event="local-exercise",
                revision=rev,
                region="Nagpur",
                message="DRILL · अभ्यास · सराव",
                issued=t,
                expires=plus(t, 1200),
                polygon={
                    "type": "Polygon",
                    "coordinates": [
                        [[79, 21], [79.2, 21], [79.2, 21.3], [79, 21.3], [79, 21]]
                    ],
                },
            )

        with transaction(write=True, system=True) as db:
            assert ingest(db, bulletin(), t)
            assert not ingest(db, bulletin(), t)

    records = []

    def phase(label, wanted):
        with transaction(write=True, system=True) as db:
            process(db, now())
            assert process(db, now()) == 0
        inbox = {u: call(u, "/regional") for u in clients}
        assert {
            u: [b["revision"] for b in items] for u, items in inbox.items()
        } == wanted
        records.append(
            {
                "stage": label,
                "receipt_revisions": wanted,
                "why": {u: [b["reasons"] for b in a] for u, a in inbox.items()},
            }
        )
        return inbox

    publish(1)
    a = phase("before entry", {"resident": [1], "visitor": [], "outside": []})
    assert a["resident"][0]["reasons"] == ["farm", "home"]
    for i in range(2):
        call(
            "visitor",
            "/areas",
            {
                "tag": "current",
                "region": "Nagpur",
                "consent": True,
                "lat": 21.15,
                "lng": 79.09,
                "captured": now(),
            },
        )
    b = phase(
        "after two position updates", {"resident": [1], "visitor": [1], "outside": []}
    )
    assert b["visitor"][0]["reasons"] == ["current"]
    rid = b["visitor"][0]["id"]
    call("outside", f"/regional/{rid}/opened", {}, expected=403)
    call("visitor", f"/regional/{rid}/opened", {})
    call("visitor", "/areas/current", method="DELETE")
    publish(2)
    phase(
        "after departure and revision",
        {"resident": [2, 1], "visitor": [1], "outside": []},
    )
    out = ROOT / "artifacts" / "delivery-evidence.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
print(
    "PASS three separate local accounts, three supported districts, second location update, departure, correction and denied observation"
)
