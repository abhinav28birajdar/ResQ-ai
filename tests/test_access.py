import secrets

import pyotp
from test_operations import action, sos

from services.api import accounts, database


def test_T14_verified_loop(api, monkeypatch):
    monkeypatch.setenv("RESQ_ENV", "development")
    api("/workspace", "admin", status=403)
    step = [3000000000]
    monkeypatch.setattr(accounts, "time", type("Clock", (), {"time": lambda: step[0]}))
    logins = {}

    def login(role):
        api.client.cookies.clear()
        details, secret = logins[role]
        step[0] += 30
        otp = pyotp.TOTP(secret).at(step[0]) if secret else ""
        return api("/auth/login", body={**details, "otp": otp})["user"]

    ids = {}
    for role in ("admin", "operator", "responder", "citizen"):
        api.client.cookies.clear()
        details = {"email": role + "@example.org", "password": secrets.token_hex(20)}
        form = {**details, "name": role, "region": "Pune"}
        api("/auth/register", body={**form, "role": "admin"}, status=422)
        api("/auth/register", body=form)
        api("/auth/login", body=details, status=401)
        code = max(
            (database.DATA / "mail").iterdir(), key=lambda p: p.stat().st_mtime_ns
        ).read_text()
        api("/auth/redeem", body={"code": code})
        api("/auth/redeem", body={"code": code}, status=400)
        logins[role] = (details, None)
        user = login(role)
        assert user["role"] == "citizen"
        ids[role] = user["id"]
        api("/admin", "admin", status=403)
        if role == "citizen":
            continue
        secret = api("/auth/enroll", body={})["secret"]
        api("/auth/confirm", body={"otp": pyotp.TOTP(secret).at(step[0])})
        logins[role] = (details, secret)
        if role == "admin":
            with database.transaction(write=True) as db:
                accounts.bootstrap(db, user["id"])
            api("/workspace", status=401)
        else:
            api("/auth/request", body={"role": role})
            path = "/auth/applications/" + str(user["id"])
            api(path, body={"role": role, "approve": True}, status=403)
            login("admin")
            assert api("/auth/applications")[0]["role"] == role
            api(path, body={"role": role, "approve": True})
    first = api("/reports", body=sos())
    login("operator")
    r = action(api, first, "acknowledge", priority="high")
    r = action(api, r, "assign", responder_id=ids["responder"])
    login("responder")
    r = action(api, r, "accept")
    action(api, r, "resolve")
    database.engine.dispose()
    login("citizen")
    assert api("/reports/1")["status"] == "resolved"
    api("/auth/recover", body={"email": details["email"]})
    new = secrets.token_hex(20)
    api(
        "/auth/redeem",
        body={
            "code": next((database.DATA / "mail").glob("*reset.txt")).read_text(),
            "password": new,
        },
    )
    api("/workspace", status=401)
    api("/auth/login", body=details, status=401)
    details["password"] = new
    api.client.cookies.clear()
    android = {"host": "10.0.2.2:8181", "x-resq-region": "Pune"}
    assert api.client.get("/api/v1/health", headers=android).status_code == 200
    native = api.client.post(
        "/api/v1/auth/login",
        json={**details, "native": True, "device": "android"},
        headers=android,
    )
    assert native.status_code == 200 and not native.cookies
    auth = native.json()
    headers = {
        **android,
        "authorization": "Bearer " + auth["token"],
        "x-resq-account": str(auth["user"]["id"]),
    }
    assert (
        api.client.get("/api/v1/workspace", headers=headers).json()["role"] == "citizen"
    )
    assert (
        api.client.post("/api/v1/auth/logout", headers=headers, json={}).status_code
        == 200
    )
    assert api.client.get("/api/v1/workspace", headers=headers).status_code == 401
    login("citizen")
    api("/auth/logout", body={})
    api("/workspace", status=403)
