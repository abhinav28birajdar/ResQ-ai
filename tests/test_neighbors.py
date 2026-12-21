from services.api.database import now, transaction
from services.api.neighbors import expire
from services.api.schema_v4 import Notice, Pair

invite = {"code": "a1" * 16, "consent": True}


def test_private_pair(api):
    api("/neighbors/pair/invite", "operator", invite, status=403)
    api("/neighbors/pair/invite", "citizen", {**invite, "consent": False}, status=422)
    a = api("/neighbors/pair/invite", "citizen", invite, key="123")
    assert a == api("/neighbors/pair/invite", "citizen", invite, key="123")
    path = f"/neighbors/status/{a['id']}"
    api(path, "citizen", {"status": "ok"}, status=409)
    api("/neighbors/pair/join", "citizen", invite, status=404)
    assert api("/neighbors/pair/join", "citizen2", invite) == a
    api("/neighbors/pair/join", "citizen", invite, region="Mumbai", status=404)
    assert not api("/neighbors", "operator")["pairs"]
    api(path, "citizen", {"status": "contact"})
    api(path, "citizen2", {"status": "ok"})
    assert api("/neighbors", "citizen")["pairs"][0]["other"] == "ok"
    assert api("/neighbors", "citizen2")["pairs"][0]["other"] == "contact"
    api(path, "citizen", {"status": "close"}, region="Mumbai", status=404)
    assert invite["code"] not in str(api("/export", "citizen"))
    api(path, "citizen2", {"status": "close"})
    assert not api("/neighbors", "citizen")["pairs"]


def test_visibility(api):
    offer = {"kind": "offer", "category": "water"}
    api("/neighbors/list", "citizen", {**offer, "name": "private"}, status=422)
    n = api("/neighbors/list", "citizen", offer)
    path = f"/neighbors/list/{n['id']}"
    assert api("/neighbors", "operator")["listings"][0]["state"] == "pending"
    assert not api("/neighbors", "citizen2")["listings"]
    api(path, "citizen", {"action": "publish"}, status=403)
    api(path, "operator", {"action": "publish"}, region="Nagpur", status=404)
    api(path, "operator", {"action": "publish"})
    api(path, "operator", {"action": "publish"}, status=409)
    public = api("/neighbors", "citizen2")["listings"][0]
    assert "uid" not in public and not public["mine"]
    assert not api("/neighbors", "citizen", region="Mumbai")["listings"]
    api(path, "citizen2", {"action": "withdraw"}, status=404)
    api(path, "citizen", {"action": "withdraw"})
    assert not api("/neighbors", "citizen2")["listings"]
    api("/neighbors/pair/invite", "citizen", invite)
    api("/neighbors/pair/join", "citizen2", invite)
    api("/workspace", "citizen", method="DELETE")
    assert not api("/neighbors", "citizen2")["pairs"]
    assert not api("/neighbors", "citizen")["listings"]


def test_expiry(api):
    api("/neighbors/pair/invite", "citizen", invite)
    api("/neighbors/list", "citizen", {"kind": "need", "category": "bedding"})
    with transaction() as db:
        db.query(Pair).one().expires = now(seconds=-1)
    api("/neighbors/pair/join", "citizen2", invite, status=404)
    assert not api("/neighbors", "citizen")["pairs"]
    with transaction() as db:
        expire(db, now(days=2))
        assert not db.query(Pair).count() and not db.query(Notice).count()
