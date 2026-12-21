import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from test_operations import demand

from services.api.database import iso, now, transaction
from services.api.delivery import ingest, match, plus, process
from services.api.schema_v3 import Bulletin, Subscription

area = {
    "type": "Polygon",
    "coordinates": [
        [[73, 18], [74, 18], [74, 19], [73, 19], [73, 18]],
        [[73.2, 18.2], [73.4, 18.2], [73.4, 18.4], [73.2, 18.4], [73.2, 18.2]],
    ],
}
start = iso(datetime.fromisoformat("2026-06-01T08:00:00+05:30"))


def bulletin(rev=1, **changes):
    fields = {
        "event": "exercise",
        "revision": rev,
        "region": "Pune",
        "message": "DRILL · अभ्यास · सराव",
        "issued": start,
        "onset": plus(start, 7200),
        "expires": plus(start, 21600),
        "polygon": area,
    }
    return Bulletin(**{**fields, **changes})


def follow(api, tag="home", user="citizen", x=73.5, y=18.5):
    return api(
        "/areas",
        user,
        {
            "region": "Pune",
            "tag": tag,
            "lng": x,
            "lat": y,
            "consent": True,
            "captured": now(),
        },
    )


def test_T19_boundaries(api):
    b = bulletin()

    def result(x, y, accuracy=0, expires=None):
        return match(
            b,
            [
                Subscription(
                    tag="farm",
                    region="Pune",
                    point=json.dumps([x, y, accuracy]),
                    expires=expires,
                )
            ],
            start,
        )

    assert result(73, 18) == ["farm"]
    assert result(73, 18, 50) == ["farm · nearby, uncertain"]
    assert (
        not result(73.3, 18.3)
        and not result(75, 18)
        and not result(73.5, 18.5, expires=start)
    )
    follow(api)
    follow(api, "farm")
    follow(api, user="citizen2", x=75)
    with transaction(write=True) as db:
        ingest(db, b, start)
        assert process(db, start) == 1
    assert len(api("/regional")) == 1 and api("/regional")[0]["reasons"] == [
        "farm",
        "home",
    ]
    assert api("/regional", "citizen2") == []
    for tag in ("farm", "home"):
        api("/areas/" + tag, method="DELETE")
    with transaction(write=True) as db:
        process(db, plus(start, 3600))
    assert len(api("/regional")) == 1
    api(
        "/areas",
        body={
            "tag": "current",
            "consent": True,
            "region": "Pune",
            "lat": 18,
            "lng": 73,
            "captured": now(minutes=-10),
        },
        status=422,
    )


def test_T20_enter_leave(api):
    at = now()
    with transaction(write=True) as db:
        ingest(db, bulletin(issued=at, onset=None, expires=plus(at, 600)), at)
    for _ in range(2):
        follow(api, "current")
    with transaction(write=True) as db:
        assert process(db, now()) == 1
    follow(api, "current", x=77)
    with transaction(write=True) as db:
        ingest(db, bulletin(2, issued=at, onset=None, expires=plus(at, 600)), at)
        assert process(db, now()) == 0
    follow(api, "farm")
    with transaction(write=True) as db:
        assert process(db, now()) == 1
    assert len(api("/regional")) == 2


def test_T20_three_district_drill(api):
    from test_operations import sos

    from services.regions import CENTRES, REGIONS

    assert tuple(CENTRES) == REGIONS
    for region in REGIONS:
        assert api("/facilities?region=" + region)[0]["location"].endswith(region)
    at = now()
    footprint = {
        "type": "Polygon",
        "coordinates": [[[79, 21], [79.2, 21], [79.2, 21.3], [79, 21.3], [79, 21]]],
    }

    def publish(revision):
        with transaction(write=True, system=True) as db:
            assert ingest(
                db,
                bulletin(
                    revision,
                    region="Nagpur",
                    polygon=footprint,
                    issued=at,
                    onset=None,
                    expires=plus(at, 600),
                ),
                at,
            )
            return process(db, now())

    follow(api, "home")
    assert publish(1) == 0
    for _ in range(2):
        api(
            "/areas",
            body={
                "region": "Nagpur",
                "tag": "current",
                "lng": 79.0882,
                "lat": 21.1458,
                "consent": True,
                "captured": now(),
            },
        )
    with transaction(write=True, system=True) as db:
        assert process(db, now()) == 1
        assert process(db, now()) == 0
    assert [b["reasons"] for b in api("/regional")] == [["current"]]
    assert api("/regional", region="Mumbai") == []
    api("/areas/current", method="DELETE")
    assert publish(2) == 0
    receipt = api("/reports", body=sos(lat=21.1458, lng=79.0882), region="Nagpur")
    assert api("/reports", "operator", region="Nagpur")[0]["id"] == receipt["id"]
    for region in ("Pune", "Mumbai"):
        assert not api("/reports", "operator", region=region)


def test_T21_clock(api):
    follow(api)
    with transaction(write=True) as db:
        assert ingest(db, bulletin(), start)
        assert process(db, start) == 1
        assert process(db, plus(start, 3599)) == 0
        assert process(db, plus(start, 3600)) == 1
        assert process(db, plus(start, 3600)) == 0
        late = plus(start, 6000)
        for b in (bulletin(event="late"), bulletin(event="unknown", onset=None)):
            ingest(db, b, late)
        assert process(db, late) == 2
        assert process(db, plus(start, 7000)) == 0
    assert [r["lead_minutes"] for r in api("/regional")] == [None, 20, 60, 120]


def test_T22_replay(api):
    follow(api)
    with transaction(write=True) as db:
        ingest(db, bulletin(), start)
        process(db, start)
        ingest(db, bulletin(2, onset=plus(start, 10800)), plus(start, 60))
    with transaction(write=True) as db:
        assert not ingest(db, bulletin(), plus(start, 100))
        assert not ingest(db, bulletin(2), plus(start, 100))
        assert process(db, plus(start, 3600)) == 1
        ingest(db, bulletin(3, cancelled=True), plus(start, 4000))
        assert process(db, plus(start, 7200)) == 1
    assert [r["kind"] for r in api("/regional")] == ["cancel", "update", "initial"]


def test_T25_district(api):
    draft = {
        "text": "Water is entering my house",
        "category": "flood",
        "language": "en",
        "region": "Pune",
    }
    api("/threads", body=draft, status=422)
    draft["confirmed"] = True
    for _ in range(2):
        api("/threads", body=draft, key="confirmed")
    assert len(api("/threads", "operator")) == 1
    assert (
        api("/threads", "citizen2")
        == api("/threads", "operator", region="Mumbai")
        == []
    )
    reply = {"text": "Drill reply", "language": "en", "confirmed": True}
    api("/threads/1/posts", "operator", reply, region="Mumbai", status=404)
    api("/threads/1/posts", "operator", reply)
    assert api("/threads")[0]["posts"][1]["body"] == "Drill reply"
    api("/threads", body={**draft, "region": "unmapped"})
    assert (
        len(api("/threads", "operator")) == 1
        and api("/threads", "admin")[0]["status"] == "unmapped"
    )


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_T26_T27_balance(api, lang):
    values = {
        "area": 100,
        "rain": 25,
        "efficiency": 0.8,
        "capacity": 3000,
        "fill": 1500,
        "language": lang,
        "forecast": [25, 0],
    }
    result = api("/water/calculate", None, values)
    assert [
        result[k] for k in ("gross", "collectable", "stored", "overflow", "days")
    ] == [2500, 2000, 1500, 500, None]
    assert result["daily"][0]["closing"] == 3000
    for bad in ({"area": -1}, {"fill": 3001}, {"demand": -1}, {"efficiency": 2}):
        api("/water/calculate", None, {**values, **bad}, status=422)
    api(
        "/water/plans",
        body={
            "name": "Roof",
            "catchment": "Roof",
            "use": "farm",
            "measurements": values,
            "confirmed": True,
            "reminder": now(days=1),
        },
    )
    assert api("/water/plans", "citizen2") == []
    assert (
        api("/water/calculate", None, api("/water/plans")[0]["measurements"]) == result
    )


def test_T27_single_reminder(api):
    from services.api.hub import upkeep

    measurements = {
        "area": 100,
        "rain": 25,
        "efficiency": 0.8,
        "capacity": 3000,
        "fill": 1500,
    }
    api(
        "/water/plans",
        body={
            "name": "Rain tank",
            "catchment": "roof",
            "use": "farm",
            "measurements": measurements,
            "confirmed": True,
            "reminder": now(hours=1),
        },
    )
    assert api("/water/plans")[0]["reminder"]
    for _ in range(2):
        with transaction(write=True, system=True) as db:
            upkeep(db, lambda **kw: now(hours=2, **kw))
    assert api("/water/plans")[0]["reminder"] is None
    assert (
        sum(
            n["message"] == "Routine water plan check due"
            for n in api("/notifications")
        )
        == 1
    )
    assert not any(
        n["message"] == "Routine water plan check due"
        for n in api("/notifications", "citizen2")
    )


def test_T27_concurrent_water(api):
    s = api("/stock", "ngo", {"item": "water", "delta": 4, "note": "Verified drum"})
    requests = [demand(api, s), demand(api, s)]

    def reserve(k):
        return api(
            "/reservations",
            ["operator", "operator2"][k],
            {
                "stock_id": s["id"],
                "quantity": 4,
                "note": "Verified",
                "request_id": requests[k]["id"],
            },
            raw=True,
            status=None,
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(reserve, [0, 1])) == [200, 409]
