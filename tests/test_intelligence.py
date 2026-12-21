"""Public information, local evidence interpretation and constrained planning."""

import io
import json
from datetime import date, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from services.intelligence import feeds, met
from services.intelligence.analysis import analyze_media, analyze_report, spans
from services.intelligence.evaluate import CASES, evaluate
from services.intelligence.evaluate_voice import distance
from services.intelligence.guidance import library, retrieve
from services.intelligence.planning import plan, validate
from services.intelligence.router import router


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(feeds, "CACHE", tmp_path)
    for name in ("_MEMORY", "_LOCKS", "_RETRY"):
        monkeypatch.setattr(feeds, name, {})
    monkeypatch.setenv("RESQ_OFFLINE", "1")
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    ("lang", "query"), [("en", "flood"), ("mr", "पूर"), ("hi", "बाढ़")]
)
def test_t08_supported_abstain_and_conflict(client, lang, query):
    reviewed = date(2026, 12, 20)
    answer = retrieve(lang, query, today=reviewed)
    row = answer["guides"][0]
    assert row["hazard"] == "flood" and row["language"] == lang
    assert row["url"].startswith("https://sdma.maharashtra.gov.in/")
    assert retrieve(lang, query, today=date(2028, 1, 1))["reason"] == "outdated"
    assert (
        retrieve(
            lang,
            query,
            cards=library(lang) + [dict(row, text="disagreement")],
            today=reviewed,
        )["reason"]
        == "conflict"
    )
    unsupported = client.get(
        "/api/v1/guidance", params={"language": lang, "q": "temperature on Mars"}
    ).json()
    assert unsupported["guides"] == [] and "112" in unsupported["fallback"]
    contacts = client.get("/api/v1/contacts", params={"language": lang}).json()
    assert [r["number"] for r in contacts] == ["112", "108", "1070"]


def test_public_scope_and_unknown_capacity(client):
    assert client.get("/api/v1/live?region=Delhi").status_code == 422
    assert client.get("/api/v1/guidance?language=none").status_code == 422
    for city in feeds.CENTRES:
        facilities = client.get("/api/v1/facilities", params={"region": city}).json()
        assert all(
            f["capacity"] is None and f["url"].startswith("https://")
            for f in facilities
        )
        assert any(f["lat"] and f["lng"] for f in facilities)


def test_t09_cache_never_upgrades_old_information(client):
    data = client.get("/api/v1/live").json()
    assert data["weather"] is None and data["events"] == []
    assert all(s["status"] == "unavailable" for s in data["sources"])
    old = feeds.iso(feeds.utc() - timedelta(hours=2))
    quake = {
        "id": "test",
        "lat": 18.52,
        "lng": 73.85,
        "time": old,
        "updated_at": old,
        "hazard": "earthquake",
    }
    feeds.save_cache("usgs", {"fetched_at": old, "observed_at": old, "data": [quake]})
    feeds._MEMORY.clear()
    data = client.get("/api/v1/live").json()
    assert data["events"][0]["stale"] and data["events"][0]["scope"] == "local"
    expired = feeds.iso(feeds.utc() - timedelta(days=2))
    feeds.save_cache(
        "usgs", {"fetched_at": expired, "observed_at": old, "data": [quake]}
    )
    assert not client.get("/api/v1/live").json()["events"]


def test_source_timeout_isolated(client, monkeypatch):
    monkeypatch.delenv("RESQ_OFFLINE")
    calls = []

    async def failed(self):
        calls.append(self.name)
        raise TimeoutError

    async def secondary_failed(client, coords, previous):
        calls.append(met.NAME)
        raise TimeoutError

    monkeypatch.setattr(feeds.Provider, "fetch", failed)
    monkeypatch.setattr(met, "download", secondary_failed)
    for _ in range(2):
        data = client.get("/api/v1/live").json()
        assert all(s["status"] == "unavailable" for s in data["sources"])
    assert sorted(calls) == sorted(
        [p.name for p in feeds.providers("Pune")] + [met.NAME]
    )


def test_sachet_public_validity():
    now = feeds.utc()
    xml = f"""<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
       <status>Actual</status><scope>Public</scope><msgType>Alert</msgType>
       <sent>{feeds.iso(now - timedelta(hours=1))}</sent><identifier>fixture</identifier><info><category>Met</category>
       <event>Pre Fire Alert</event><expires>{feeds.iso(now + timedelta(hours=1))}</expires><headline>Fixture</headline>
       <area><areaDesc>Maharashtra</areaDesc></area></info></alert>"""
    events, _ = feeds.cap_alert(xml.encode(), "1")
    assert events[0]["hazard"] == "wildfire"
    for original, replacement in [
        ("Actual", "Test"),
        ("Public", "Private"),
        (events[0]["expires_at"], events[0]["time"]),
    ]:
        assert not feeds.cap_alert(xml.replace(original, replacement).encode(), "1")[0]
    with pytest.raises(ValueError):
        feeds.cap_alert(b"<!DOCTYPE alert><alert/>", "1")


def test_gdacs_feed():
    stamp = "Sat, 19 Dec 2026 12:00:00 GMT"
    item = f"""<item><eventid>11</eventid><eventtype>FL</eventtype>
       <iscurrent>true</iscurrent><country>Test fixture</country><point>18 73</point>
       <alertlevel>Green</alertlevel><fromdate>{stamp}</fromdate><todate>{stamp}</todate>
       <datemodified>{stamp}</datemodified></item>"""
    rss = f"<rss><channel><pubDate>{stamp}</pubDate>{item}{item}</channel></rss>"
    events, observed = feeds.gdacs_feed(rss.encode())
    assert len(events) == 1 and events[0]["hazard"] == "flood"
    assert observed == "2026-12-19T12:00:00Z"
    assert feeds.gdacs_feed(rss.replace("18 73", "181 73").encode())[0] == []


def test_forecast_indicator_is_separate():
    w = {
        "hourly": [
            {
                "time": "2026-12-19T03:00:00Z",
                "temperature": 25,
                "code": 95,
                "condition": "Thunderstorm",
                "rain_chance": 80,
            }
        ],
        "source": {"url": "https://open-meteo.com/"},
        "time": "2026-12-19T02:30:00Z",
    }
    assert feeds.outlook(w, "Pune", 0)["hazard"] == "weather"
    w["hourly"][0]["code"] = 1
    assert feeds.outlook(w, "Pune", 0) is None


def test_analysis_preserves_spans_and_conflicts():
    rows = json.loads(CASES.read_bytes())["messages"]
    for _, text, _ in rows:
        for match in spans(text):
            assert text[match["start"] : match["end"]] == match["text"]
    msg = {
        "id": 1,
        "people": 4,
        "description": "3 people trapped at bridge",
        "created_at": feeds.iso(feeds.utc()),
        "region": "Pune",
    }
    peers = [{**msg, "id": 2, "people": 3}, {**msg, "id": 3, "region": "Mumbai"}]
    result = analyze_report(msg, peers)
    assert result["conflicts"] and [d["id"] for d in result["duplicates"]] == [2]
    assert result["duplicates"][0]["conflicts"]
    assert "priority" not in result and "status" not in result


def test_t15_quality_flags_and_unavailable_speech(monkeypatch, tmp_path):
    buf = io.BytesIO()
    Image.new("RGB", (32, 32)).save(buf, format="PNG")
    assert "Very dark" in analyze_media(buf.getvalue(), "image/png")["flags"]
    monkeypatch.setenv("RESQ_VOICE_PYTHON", str(tmp_path / "absent"))
    assert analyze_media(b"", "audio/wav")["status"] == "unavailable"
    assert distance(["a", "b", "c"], ["b", "d"]) == 2


def test_t16_no_mutation_compliance_and_coverage():
    stock = {
        "id": 1,
        "item": "food",
        "quantity": 9,
        "committed": 3,
        "capacity": 5,
        "travel_minutes": 6,
        "org_id": 1,
    }
    request = {
        "id": 1,
        "item": "Food",
        "quantity": 8,
        "committed": 2,
        "delivered": 0,
        "capacity": 6,
        "max_minutes": 8,
        "org_id": 1,
        "status": "approved",
        "accessible": True,
    }
    assert validate(request, stock, 5) is None
    assert validate(request, stock, 6)
    for changes in [
        {"org_id": 2},
        {"max_minutes": 2},
        {"status": "pending"},
        {"accessible": False},
        {"item": "personnel"},
    ]:
        assert validate({**request, **changes}, stock, 1)
    before = json.dumps([stock, request])
    result = plan([stock], [request])
    assert result["optimized"][0]["unmet"] == 1
    assert json.dumps([stock, request]) == before
    report = evaluate()
    for case in report["allocation"]:
        assert case["optimized"]["violations"] == case["greedy"]["violations"] == 0
        assert case["optimized"]["unmet"] <= case["greedy"]["unmet"]
    assert report["allocation"][1]["optimized"]["unmet"] == 0
    assert report["guidance"]["abstained"] == report["guidance"]["unsupported"]
