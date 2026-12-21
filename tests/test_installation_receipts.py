"""Exercise real sessions and delivery rows without any external transport."""

from secrets import token_hex

import pytest
from sqlalchemy import select

from services.api import accounts, database, federation, routine
from services.api.schema_v3 import Bulletin, Delivery, Installation


@pytest.fixture
def devices(api):
    login = {"email": "resident@example.org", "password": token_hex(20)}
    api("/auth/register", body={**login, "name": "Test resident", "region": "Pune"})
    code = next((database.DATA / "mail").glob("*verify.txt")).read_text()
    api("/auth/redeem", body={"code": code})
    sessions = []
    for _ in range(2):
        api.client.cookies.clear()
        api("/auth/login", body=login)
        token = token_hex(32)
        handle = api("/routine/register", body=registration(token))["installation"]
        sessions.append((api.client.cookies[accounts.COOKIE], handle, token))
    return sessions


def registration(token):
    return {"token": token, "consent": True, "language": "en"}


def signin(api, session):
    api.client.cookies.clear()
    api.client.cookies.set(accounts.COOKIE, session[0])


def prepare(handle, accepted=True):
    with database.transaction(write=True) as db:
        inst = db.scalar(select(Installation).where(Installation.handle == handle))
        routine.queue(db, inst, "tank_check", token_hex(8), database.now())
        db.flush()
        item = db.scalar(select(Delivery).order_by(Delivery.id.desc()))
        if accepted:
            item.state = "provider accepted"
        return item.identity


def test_T23_same_account_different_installations(api, devices):
    first, second = devices
    ref = prepare(first[1])
    endpoint = f"/routine/{ref}/observe"
    signin(api, second)
    api(endpoint, body={}, status=403)
    assert api("/routine/history") == []
    signin(api, first)
    assert api("/routine/history")[0]["received"] is None
    assert api(endpoint, body={}) == {"kind": "tank_check"}
    first_time = api("/routine/history")[0]["received"]
    assert first_time
    api(endpoint, body={})
    assert api("/routine/history")[0]["received"] == first_time


@pytest.mark.parametrize(
    "reason",
    ["expired", "withdrawn", "transferred", "unknown", "evacuation", "bulletin"],
)
def test_T23_late_or_invalid_receipt(api, devices, reason):
    first, second = devices
    ref = prepare(first[1])
    signin(api, first)
    if reason == "withdrawn":
        api("/routine/register", method="DELETE")
    elif reason == "transferred":
        signin(api, second)
        api("/routine/register", body=registration(first[2]))
        signin(api, first)
    else:
        with database.transaction(write=True) as db:
            row = db.scalar(select(Delivery).where(Delivery.identity == ref))
            if reason == "expired":
                row.expiry = database.now(seconds=-1)
            elif reason == "bulletin":
                b = Bulletin(
                    event="exercise",
                    revision=1,
                    region="Pune",
                    message="Drill",
                    issued=database.now(),
                    received=database.now(),
                    expires=database.now(hours=1),
                )
                db.add(b)
                db.flush()
                row.bulletin = b.id
            else:
                row.kind = reason
    api(f"/routine/{ref}/observe", body={}, status=403)
    with database.transaction() as db:
        assert not db.scalar(select(Delivery.received).where(Delivery.identity == ref))


def test_T23_opt_in_again_must_not_resume_old_queue(api, devices):
    first, _ = devices
    signin(api, first)
    ref = prepare(first[1], accepted=False)
    old = prepare(first[1])
    api("/routine/register", method="DELETE")
    api("/routine/register", body=registration(token_hex(32)))
    api(f"/routine/{old}/observe", body={}, status=403)
    sent = []
    with database.transaction(write=True) as db:
        routine.dispatch(db, database.now(), lambda *args: sent.append(args))
        row = db.scalar(select(Delivery).where(Delivery.identity == ref))
        assert not sent and row.state == "suppressed"


def test_T23_only_authorized_session_reaches_sdk_boundary(api, devices, monkeypatch):
    from firebase_admin import messaging

    first, second = devices
    sent = []
    monkeypatch.setenv("RESQ_FIREBASE_PROJECT", "demo-resq")
    monkeypatch.setenv("RESQ_ROUTINE_TEST_HANDLE", first[1])
    monkeypatch.setattr(federation, "firebase", lambda: None)
    monkeypatch.setattr(messaging, "send", lambda message, app: sent.append(message))
    intended = prepare(first[1], accepted=False)
    other = prepare(second[1], accepted=False)
    with database.transaction(write=True) as db:
        for _ in range(2):
            routine.dispatch(db, database.now())
        rows = dict(db.execute(select(Delivery.identity, Delivery.state)).all())
    assert rows == {intended: "provider accepted", other: "unavailable"}
    assert len(sent) == 1 and sent[0].token == first[2]
    assert sent[0].data == {"kind": "tank_check", "path": "#water", "ref": intended}
    signin(api, first)
    assert api("/routine/history")[0]["received"] is None


def test_T23_invalid_token_ends_pending_attempts(devices):
    class UnregisteredError(Exception):
        pass

    def reject(*args):
        raise UnregisteredError()

    first, _ = devices
    prepare(first[1], accepted=False)
    prepare(first[1], accepted=False)
    with database.transaction(write=True) as db:
        routine.dispatch(db, database.now(), reject)
        assert sorted(db.scalars(select(Delivery.state))) == [
            "invalid token",
            "suppressed",
        ]
        inst = db.scalar(select(Installation).where(Installation.handle == first[1]))
        assert not inst.routine and inst.token is None
