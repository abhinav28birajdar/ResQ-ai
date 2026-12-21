"""Exercise the backup path with deterministic synthetic forecast intervals."""

import asyncio
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from services.intelligence import feeds, met

AT = datetime(2026, 12, 20, 16, tzinfo=UTC)


def document():
    entries = []
    for h in range(24 * 9):
        entries.append(
            {
                "time": feeds.iso(AT + timedelta(hours=h)),
                "data": {
                    "instant": {
                        "details": {
                            "air_temperature": h % 24,
                            "wind_speed": 2,
                            "relative_humidity": 55,
                        }
                    },
                    "next_1_hours": {
                        "summary": {"symbol_code": "heavyrain_night"},
                        "details": {"precipitation_amount": 1},
                    },
                    "next_6_hours": {
                        "summary": {"symbol_code": "rain"},
                        "details": {"precipitation_amount": 2},
                    },
                },
            }
        )
    return {"timeseries": entries, "meta": {"updated_at": feeds.iso(AT)}}


def test_full_utc_days_and_missing_inputs():
    doc = document()
    result = met.forecast(doc, AT)
    assert result["wind_kph"] == 7.2 and result["is_day"] is False
    assert result["feels_like"] is None and result["hourly"][0]["rain_chance"] is None
    assert len(result["hourly"]) == 24 and len(result["daily"]) == 7
    assert result["daily"][0]["date"] == "2026-12-21"
    assert result["daily"][0]["rain_mm"] == 8
    del doc["timeseries"][8]["data"]["next_6_hours"]
    assert met.forecast(doc, AT)["daily"] == []
    doc["timeseries"][0]["data"]["next_1_hours"]["details"]["precipitation_amount"] = -1
    with pytest.raises(ValueError):
        met.forecast(doc, AT)


def test_switch_cache_revalidate_and_offline(monkeypatch, tmp_path):
    now = AT
    calls = []
    stamp = format_datetime(AT, usegmt=True)

    async def download(client, coords, prior):
        assert coords == feeds.CENTRES["Nagpur"]
        if calls:
            assert prior["modified"] == stamp
        calls.append(coords)
        return document(), {
            "Last-Modified": stamp,
            "Expires": format_datetime(now + timedelta(hours=1), usegmt=True),
        }

    monkeypatch.setattr(feeds, "CACHE", tmp_path)
    for name in ("_MEMORY", "_RETRY", "_LOCKS"):
        monkeypatch.setattr(feeds, name, {})
    monkeypatch.setattr(feeds, "utc", lambda: now)
    monkeypatch.setattr(met, "download", download)
    monkeypatch.setattr(
        feeds,
        "providers",
        lambda region: [feeds.Provider(feeds.WEATHER, "", "", region, 600)],
    )
    monkeypatch.setenv("RESQ_OFFLINE", "0")

    async def fail(self):
        raise httpx.ConnectError("Unavailable")

    monkeypatch.setattr(feeds.Provider, "fetch", fail)

    def read():
        return asyncio.run(feeds.latest("Nagpur", "mr"))

    first = read()
    assert [s["status"] for s in first["sources"]] == ["unavailable", "fresh"]
    assert first["events"][0]["source"] == met.NAME
    assert "1 mm" in first["events"][0]["description"]
    assert first["weather"]["condition"] == "मुसळधार पाऊस"
    feeds._MEMORY.clear()
    now += timedelta(minutes=45)
    read()
    assert len(calls) == 1
    now += timedelta(minutes=16)
    read()
    assert len(calls) == 2
    monkeypatch.setenv("RESQ_OFFLINE", "1")
    stale = read()
    assert stale["weather"]["source"]["status"] == "stale" and stale["events"] == []
    assert len(calls) == 2


def test_conditional_request():
    def respond(request):
        assert request.headers["If-Modified-Since"] == format_datetime(AT, usegmt=True)
        assert request.headers["User-Agent"] == met.AGENT
        assert request.url.params["lat"] == "18.5204"
        return httpx.Response(304)

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            whole = document()
            data, _ = await met.download(
                client,
                feeds.CENTRES["Pune"],
                {"data": whole, "modified": format_datetime(AT, usegmt=True)},
            )
            assert data is whole

    asyncio.run(check())
