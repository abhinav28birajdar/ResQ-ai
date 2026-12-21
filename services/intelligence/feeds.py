"""Read-only public feeds. No device locations, private data or report access."""

import asyncio
import copy
import json
import logging
import math
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree

import httpx

from services.regions import CENTRES

from .analysis import distance_km
from .guidance import INDEX

LOG = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))
FORECAST = "https://api.open-meteo.com/v1/forecast?"
SACHET = "https://sachet.ndma.gov.in/cap_public_website/"
CAP_FILE = SACHET + "FetchXMLFile?identifier="
GDACS = "https://www.gdacs.org/xml/rss.xml"
USGS = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
EONET = "https://eonet.gsfc.nasa.gov/api/v3/events?category=landslides&status=open&days=7&limit=50"
CACHE = Path(os.getenv("RESQ_DATA", ".local")) / "public-feeds-v1"
WEATHER = "Open-Meteo"
INDIA = "NDMA SACHET"
NASA = "NASA EONET"


def utc():
    return datetime.now(UTC)


def iso(t):
    return t.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def instant(value: str, default=UTC):
    dt = datetime.fromisoformat(value)
    return (
        dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=default).astimezone(UTC)
    )


def epoch(ms):
    return iso(datetime.fromtimestamp(ms / 1000, UTC))


def number(x):
    if not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("Expected a finite measurement")
    return x


def plain(x):
    # No interpreted HTML or URLs from external titles.
    return " ".join(re.sub(r"<[^>]{1,128}>", " ", str(x or "")[:800]).split())[:400]


def forecast_url(region: str):
    lat, lng = CENTRES[region]
    return FORECAST + urlencode(
        {
            "latitude": lat,
            "longitude": lng,
            "forecast_days": 7,
            "timezone": "Asia/Kolkata",
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,is_day,wind_speed_10m",
            "hourly": "temperature_2m,weather_code,precipitation_probability",
            "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max,precipitation_sum",
        }
    )


def condition(code, i):
    if code == 0:
        labels = ("Clear sky", "साफ़ आसमान", "निरभ्र आकाश")
    elif code == 1:
        labels = ("Mainly clear", "ज़्यादातर साफ़", "मुख्यतः निरभ्र")
    elif code == 2:
        labels = ("Partly cloudy", "आंशिक बादल", "अंशतः ढगाळ")
    elif code == 3:
        labels = ("Overcast", "बादल छाए हैं", "ढगाळ")
    elif code in (45, 48):
        labels = ("Fog", "कोहरा", "धुके")
    elif code in (51, 53, 55, 56, 57):
        labels = ("Drizzle", "बूंदाबांदी", "रिमझिम")
    elif code in (61, 80):
        labels = ("Light rain", "हल्की बारिश", "हलका पाऊस")
    elif code in (63, 66, 67, 81):
        labels = ("Rain", "बारिश", "पाऊस")
    elif code in (65, 82):
        labels = ("Heavy rain", "तेज़ बारिश", "मुसळधार पाऊस")
    elif code in (71, 73, 75, 77, 85, 86):
        labels = ("Snow", "बर्फ़बारी", "हिमवर्षाव")
    elif code in (95, 96, 99):
        labels = ("Thunderstorm", "गरज के साथ बारिश", "विजांच्या कडकडाटासह पाऊस")
    else:
        labels = ("Unknown", "अज्ञात", "अज्ञात")
    return labels[i]


def weather_payload(doc):
    if doc["utc_offset_seconds"] != 19800:
        raise ValueError("Unexpected forecast time zone")
    c, h, d = doc["current"], doc["hourly"], doc["daily"]
    time = instant(c["time"], IST)
    now = {
        "time": iso(time),
        "temperature": number(c["temperature_2m"]),
        "feels_like": number(c["apparent_temperature"]),
        "humidity": number(c["relative_humidity_2m"]),
        "wind_kph": number(c["wind_speed_10m"]),
        "rain_mm": number(c["precipitation"]),
        "code": number(c["weather_code"]),
        "is_day": bool(number(c["is_day"])),
    }
    hourly = []
    for k, t in enumerate(h["time"]):
        dt = instant(t, IST)
        if time <= dt < time + timedelta(days=1):
            hourly.append(
                {
                    "time": iso(dt),
                    "temperature": number(h["temperature_2m"][k]),
                    "code": number(h["weather_code"][k]),
                    "rain_chance": number(h["precipitation_probability"][k]),
                }
            )
    daily = [
        {
            "date": day,
            "high": number(d["temperature_2m_max"][k]),
            "low": number(d["temperature_2m_min"][k]),
            "code": number(d["weather_code"][k]),
            "rain_chance": number(d["precipitation_probability_max"][k]),
            "rain_mm": number(d["precipitation_sum"][k]),
        }
        for k, day in enumerate(d["time"])
    ]
    return {**now, "hourly": hourly, "daily": daily}


def point(coords):
    lng, lat = map(number, coords[:2])
    if abs(lat) > 90 or abs(lng) > 180:
        raise ValueError("Invalid point")
    return {"lat": lat, "lng": lng}


def quake(f):
    p = f["properties"]
    key = f["id"]
    if p["type"] != "earthquake" or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", key):
        return
    coords = f["geometry"]["coordinates"]
    return dict(
        id="usgs-" + key,
        hazard="earthquake",
        title=plain(p["title"]),
        description=f"Magnitude {number(p['mag'])} · Depth {number(coords[2])} km · {plain(p['status'])}",
        place=plain(p["place"]) or "USGS",
        time=epoch(p["time"]),
        updated_at=epoch(p["updated"]),
        severity="info",
        url="https://earthquake.usgs.gov/earthquakes/eventpage/" + key,
        source="USGS",
        **point(coords),
    )


def disaster(item):
    def value(name):
        return (item.findtext("{*}" + name) or "").strip()

    code = value("eventtype")
    hazard = {"TC": "cyclone", "FL": "flood", "WF": "wildfire", "LS": "landslide"}.get(
        code
    )
    if not hazard or value("iscurrent").lower() != "true":
        return
    level = value("alertlevel").lower()
    key = int(value("eventid"))
    lat, lng = map(float, value("point").split())
    start = parsedate_to_datetime(value("fromdate"))
    end = parsedate_to_datetime(value("todate"))
    obs = plain(value("severity") or value("description"))
    country = plain(value("country"))
    name = {
        "TC": "Tropical cyclone",
        "WF": "Wildfire",
        "FL": "Flood",
        "LS": "Landslide",
    }[code]
    location = country or plain(value("eventname"))
    return dict(
        id=f"gdacs-{code}-{key}",
        hazard=hazard,
        title=f"{name} · {location}" if location else plain(value("title")),
        description=f"GDACS {level} · {start.date()} – {end.date()} · {obs}",
        time=iso(start),
        updated_at=iso(parsedate_to_datetime(value("datemodified"))),
        place=location,
        severity=level if level in {"green", "orange", "red"} else "info",
        source="GDACS",
        url=f"https://www.gdacs.org/report.aspx?eventtype={code}&eventid={key}",
        **point([lng, lat]),
    )


def gdacs_feed(raw: bytes):
    xml = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", xml, re.IGNORECASE) or "\0" in xml:
        raise ValueError("Invalid feed")
    root = ElementTree.fromstring(xml)
    published = parsedate_to_datetime(root.findtext("channel/pubDate"))
    return parse_rows(root.findall("channel/item"), disaster), iso(published)


def slide(f):
    key = f["id"]
    if f.get("closed") or not re.fullmatch(r"EONET_\d+", key):
        return
    points = [p for p in f["geometry"] if p["type"] == "Point"]
    if not points:
        return
    p = max(points, key=lambda row: row["date"])
    return dict(
        id=key,
        hazard="landslide",
        title=plain(f["title"]),
        place=plain(f["title"]),
        description=plain(
            f.get("description") or "Earth Observatory Natural Event Tracker"
        ),
        time=iso(instant(points[0]["date"])),
        updated_at=iso(instant(p["date"])),
        severity="info",
        source=NASA,
        url="https://eonet.gsfc.nasa.gov/api/v3/events/" + key,
        **point(p["coordinates"]),
    )


def parse_rows(rows, fn):
    if not isinstance(rows, list):
        raise TypeError("Invalid event list")
    result = {}
    for row in rows[:1000]:
        try:
            event = fn(row)
            if (
                event
                and event["title"]
                and (
                    event["id"] not in result
                    or result[event["id"]]["updated_at"] < event["updated_at"]
                )
            ):
                result[event["id"]] = event
        except (
            KeyError,
            TypeError,
            ValueError,
            IndexError,
            AttributeError,
            OverflowError,
            OSError,
        ):
            LOG.warning("Skipping malformed %s record", fn.__name__)
    return list(result.values())


def cap_alert(raw: bytes, key: str):
    # Reject DTDs, entities and non-UTF8 input before parsing public XML.
    body = raw.decode("utf-8-sig")
    if "<!" in body or "\0" in body:
        raise ValueError("Unsupported markup in alert")
    root = ElementTree.fromstring(body)

    def val(el, tag):
        return (
            el.findtext("{urn:oasis:names:tc:emergency:cap:1.2}" + tag) or ""
        ).strip()

    if val(root, "status") != "Actual" or val(root, "scope") != "Public":
        return [], []
    kind = val(root, "msgType")
    if kind not in {"Alert", "Update", "Cancel"}:
        return [], []
    refs = (
        [x.split(",")[1] for x in val(root, "references").split() if x.count(",") == 2]
        if kind != "Alert"
        else []
    )
    if kind == "Cancel":
        return [], refs
    events = []
    for info in root.findall("{*}info"):
        start = instant(val(info, "effective") or val(root, "sent"))
        end = instant(val(info, "expires"))
        area = ", ".join(val(a, "areaDesc") for a in info.findall("{*}area"))
        if not area or not start <= utc() < end:
            continue
        name = val(info, "event")
        hazard = next(
            (
                h
                for pattern, h in [
                    ("flood", "flood"),
                    ("heat[ -]?wave|extreme heat", "heat"),
                    ("drought", "drought"),
                    ("thunderstorm|lightning|dust storm|hailstorm", "storm"),
                    ("cyclon", "cyclone"),
                    ("landslid", "landslide"),
                    ("earthquake", "earthquake"),
                    ("forest fire|pre fire|wildfire", "wildfire"),
                ]
                if re.search(pattern, name, re.IGNORECASE)
            ),
            "weather",
        )
        if hazard == "weather" and val(info, "category") not in {"Met", "Geo", "Env"}:
            continue
        title = plain(val(info, "headline") or name)
        if not title:
            continue
        events.append(
            {
                "id": "cap-" + key,
                "identifier": val(root, "identifier"),
                "language": val(info, "language")[:2],
                "hazard": hazard,
                "title": title,
                "description": plain(val(info, "description") or name),
                "place": plain(area),
                "time": iso(start),
                "updated_at": iso(instant(val(root, "sent"))),
                "expires_at": iso(end),
                "source": INDIA,
                "severity": "info",
                "url": CAP_FILE + key,
            }
        )
    return events, refs


async def read(client, url, limit=1_000_000):
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        b = bytearray()
        async for chunk in response.aiter_bytes(32_768):
            if len(b) + len(chunk) > limit:
                raise ValueError("Oversized feed")
            b.extend(chunk)
        return bytes(b)


async def sachet(client, url):
    # This publisher can serve the RSS index transformed into HTML.
    rss = (await read(client, url)).decode("utf-8-sig")
    if "CAP" not in rss and "<rss" not in rss:
        raise ValueError("Unrecognized SACHET listing")
    entries = re.findall(
        re.escape(CAP_FILE)
        + r'(\d{8,24})[^<]{0,4}.*?(?:<span class="comments">|<pubDate>)([^<]+)',
        rss,
        re.DOTALL,
    )
    keys = []
    for key, stamp in entries:
        if utc() - parsedate_to_datetime(stamp) < timedelta(days=8) and key not in keys:
            keys.append(key)
    if CAP_FILE in rss and not entries:
        raise ValueError("Invalid CAP dates")
    if len(keys) > 10:
        # Bound fan-out. Only the latest entries are checked and coverage is partial.
        LOG.info("SACHET index truncated to the ten latest messages")
    concurrency = asyncio.Semaphore(3)

    async def detail(key):
        async with concurrency:
            return cap_alert(await read(client, CAP_FILE + key, 200_000), key)

    groups = await asyncio.gather(*(detail(k) for k in keys[:10]))
    superseded = {x for _, refs in groups for x in refs}
    rows = [
        e for events, _ in groups for e in events if e["identifier"] not in superseded
    ]
    return rows, iso(parsedate_to_datetime(entries[0][1])) if entries else None


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    page: str
    cache_id: str
    ttl: int

    async def fetch(self):
        async with httpx.AsyncClient(
            timeout=7, headers={"User-Agent": "ResQLocal/1.0 (+http://localhost)"}
        ) as client:
            if self.name == INDIA:
                return await sachet(client, self.url)
            if self.name == "GDACS":
                return gdacs_feed(await read(client, self.url, 4_000_000))
            doc = json.loads(await read(client, self.url))
            if self.name == WEATHER:
                data = weather_payload(doc)
                return data, data["time"]
            if self.name == "USGS":
                return parse_rows(doc["features"], quake), epoch(
                    doc["metadata"]["generated"]
                )
            data = parse_rows(doc["events"], slide)
            return data, max((row["updated_at"] for row in data), default=None)


def providers(region):
    return [
        Provider(WEATHER, forecast_url(region), "https://open-meteo.com/", region, 600),
        Provider(
            "USGS",
            USGS,
            "https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php",
            "usgs",
            180,
        ),
        Provider("GDACS", GDACS, "https://www.gdacs.org/", "gdacs-rss", 600),
        Provider(
            INDIA,
            SACHET + "rss/rss_maharashtra.xml",
            "https://sachet.ndma.gov.in/CapFeed",
            "sachet",
            300,
        ),
        Provider(NASA, EONET, "https://eonet.gsfc.nasa.gov/", "eonet", 1800),
    ]


# TTL cache shared between languages and regions. Store public observations only.
_MEMORY = {}
_LOCKS = {}
_RETRY = {}


def load_cache(key):
    if key in _MEMORY:
        return _MEMORY[key]
    try:
        record = json.loads((CACHE / (key + ".json")).read_bytes())
        instant(record["fetched_at"])
        if record["observed_at"]:
            instant(record["observed_at"])
        if not isinstance(
            record["data"], dict if key in CENTRES or key.startswith("met-") else list
        ):
            return
        _MEMORY[key] = record
        return record
    except (OSError, ValueError, TypeError, KeyError):
        return


def save_cache(key, record):
    _MEMORY[key] = record
    try:
        CACHE.mkdir(exist_ok=True, parents=True)
        path = CACHE / (key + ".json")
        part = path.with_suffix(f".{os.getpid()}.part")
        part.write_text(json.dumps(record, allow_nan=False), encoding="utf-8")
        part.replace(path)
    except OSError:
        LOG.warning("Public feed cache cannot be saved")


async def cached(provider):
    key = provider.cache_id
    async with _LOCKS.setdefault(key, asyncio.Lock()):
        record = load_cache(key)
        now = utc()
        if record and (
            instant(record["fetched_at"]) > now + timedelta(minutes=2)
            or instant(record["fetched_at"]) < now - timedelta(hours=24)
        ):
            record = None
        old = (
            not record
            or (now - instant(record["fetched_at"])).total_seconds() >= provider.ttl
        )
        if (
            old
            and now.timestamp() >= _RETRY.get(key, 0)
            and os.getenv("RESQ_OFFLINE") != "1"
        ):
            try:
                data, observed = await asyncio.wait_for(provider.fetch(), timeout=10)
                record = {
                    "fetched_at": iso(utc()),
                    "observed_at": observed,
                    "data": data,
                }
                save_cache(key, record)
                old = False
                _RETRY.pop(key, None)
            except (
                OSError,
                httpx.HTTPError,
                LookupError,
                TypeError,
                ValueError,
                AttributeError,
                OverflowError,
                ElementTree.ParseError,
                RecursionError,
            ) as exc:
                _RETRY[key] = utc().timestamp() + 60
                LOG.warning(
                    "Could not refresh %s (%s)", provider.name, type(exc).__name__
                )
        source = {
            "name": provider.name,
            "url": provider.page,
            "status": "unavailable",
            "observed_at": None,
            "fetched_at": None,
        }
        if record:
            observation = record["observed_at"]
            if observation and provider.name in {WEATHER, "USGS", "GDACS"}:
                age = (utc() - instant(observation)).total_seconds()
                old = old or age > 3600 or age < -300
            # An index may be reachable while the last published bulletin is old.
            if provider.name in {INDIA, NASA}:
                old = (
                    old
                    or not observation
                    or not -300
                    <= (utc() - instant(observation)).total_seconds()
                    <= 86400
                )
            source.update(
                fetched_at=record["fetched_at"],
                observed_at=observation,
                status="stale" if old or os.getenv("RESQ_OFFLINE") == "1" else "fresh",
            )
            return source, copy.deepcopy(record["data"])
        return source, None


async def secondary_forecast(region):
    from . import met

    key = "met-" + region
    source = {
        "name": met.NAME,
        "url": met.PAGE,
        "status": "unavailable",
        "observed_at": None,
        "fetched_at": None,
    }
    async with _LOCKS.setdefault(key, asyncio.Lock()):
        record = load_cache(key)
        now = utc()
        try:
            if (
                record
                and not -300
                <= (now - instant(record["fetched_at"])).total_seconds()
                <= 86400
            ):
                record = None
            due = not record or now >= instant(record["expires"])
            offline = os.getenv("RESQ_OFFLINE") == "1"
            if due and not offline and now.timestamp() >= _RETRY.get(key, 0):
                _RETRY[key] = now.timestamp() + 600
                try:
                    async with httpx.AsyncClient(timeout=5) as client:
                        doc, headers = await asyncio.wait_for(
                            met.download(client, CENTRES[region], record), timeout=6
                        )
                    expiry = (
                        parsedate_to_datetime(headers["Expires"])
                        if "Expires" in headers
                        else now + timedelta(minutes=30)
                    )
                    _RETRY[key] = max(_RETRY[key], expiry.timestamp())
                    if not doc.get("timeseries"):
                        raise ValueError("Missing forecast")
                    record = {
                        "data": doc,
                        "observed_at": iso(instant(doc["meta"]["updated_at"])),
                        "modified": headers.get("Last-Modified")
                        or (record or {}).get("modified"),
                        "expires": iso(expiry),
                        "fetched_at": iso(now),
                    }
                    save_cache(key, record)
                    due = False
                except (
                    OSError,
                    httpx.HTTPError,
                    LookupError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    OverflowError,
                    RecursionError,
                ) as e:
                    LOG.warning("MET forecast refresh failed (%s)", type(e).__name__)
            if record:
                age = (now - instant(record["observed_at"])).total_seconds()
                data = met.forecast(record["data"], now)
                source.update(
                    fetched_at=record["fetched_at"],
                    observed_at=record["observed_at"],
                    status="fresh"
                    if not due and not offline and -300 <= age <= 21600
                    else "stale",
                )
                return source, data
        except (LookupError, ValueError, TypeError, AttributeError, OverflowError):
            LOG.warning("Malformed or expired MET forecast")
        return source, None


def outlook(weather, region, i):
    # Forecast signal only. Never infer a flood, evacuation or official warning.
    for h in weather["hourly"][:12]:
        if h["code"] in (65, 82, 95, 96, 99):
            heading = ("Forecast", "पूर्वानुमान", "अंदाज")[i]
            lat, lng = CENTRES[region]
            return {
                "id": f"forecast-{region}-{h['time']}-{h['code']}",
                "hazard": "weather",
                "title": f"{heading} · {h['condition']}",
                "description": f"{h['temperature']} °C · "
                + (
                    f"{h['rain_chance']}%"
                    if h["rain_chance"] is not None
                    else f"{h['rain_mm']} mm"
                ),
                "place": region,
                "time": h["time"],
                "updated_at": weather["time"],
                "lat": lat,
                "lng": lng,
                "distance_km": 0,
                "scope": "local",
                "severity": "info",
                "url": weather["source"]["url"],
                "source": weather["source"].get("name", WEATHER),
                "stale": False,
            }


async def latest(region, language):
    lat, lng = CENTRES[region]
    sources = []
    events = []
    weather = None
    i = INDEX[language]
    cap = {}
    for source, data in await asyncio.gather(*(cached(p) for p in providers(region))):
        sources.append(source)
        if source["name"] == WEATHER and source["status"] != "fresh":
            alternative, backup = await secondary_forecast(region)
            sources.append(alternative)
            if backup and (not data or alternative["status"] == "fresh"):
                source, data = alternative, backup
        if not data:
            continue
        stale = source["status"] != "fresh"
        if source["name"] in {WEATHER, "MET Norway"}:
            weather = data
            weather["source"] = source
            for row in [weather, *weather["hourly"], *weather["daily"]]:
                row["condition"] = condition(row["code"], i)
            if not stale and (event := outlook(weather, region, i)):
                events.append(event)
            continue
        for event in data:
            if source["name"] == INDIA:
                if (
                    instant(event["expires_at"]) <= utc()
                    or instant(event["time"]) > utc()
                ):
                    continue
                if event["id"] in cap and event["language"] != language:
                    continue
                # City centre is a reference only. District and state bulletins
                # have no verified point. Omit them from point-marker layers.
                event.update(
                    lat=lat, lng=lng, scope="regional", distance_km=0, stale=stale
                )
                cap[event["id"]] = event
                continue
            age = utc() - instant(event["updated_at"])
            if age > timedelta(days=7) or age < timedelta(minutes=-10):
                continue
            distance = round(distance_km(lat, lng, event["lat"], event["lng"]), 1)
            if source["name"] == "GDACS":
                label = {
                    "wildfire": ("Wildfire", "जंगल की आग", "वणवा"),
                    "flood": ("Flood", "बाढ़", "पूर"),
                    "cyclone": ("Tropical cyclone", "चक्रवात", "चक्रीवादळ"),
                    "landslide": ("Landslide", "भूस्खलन", "दरड"),
                }[event["hazard"]][i]
                event["title"] = f"{label} · {event['place']}"
                if distance <= 1500:
                    event["title"] += f" · {round(distance):,} km"
                # A recent catalog update can describe an earlier event.
                if instant(event["time"]) < utc() - timedelta(hours=24):
                    event["description"] = (
                        ("Event record", "घटना का रिकॉर्ड", "घटनेची नोंद")[i]
                        + " · "
                        + event["description"]
                    )
            event.update(
                distance_km=distance,
                scope="local"
                if distance <= 100
                else "regional"
                if distance <= 1500
                else "global",
                stale=stale,
            )
            events.append(event)
    events.extend(cap.values())
    events.sort(
        key=lambda e: (
            e["stale"],
            {"local": 0, "regional": 1, "global": 2}[e["scope"]],
            -instant(e["updated_at"]).timestamp(),
        )
    )
    # Keep all nearby events and cap repetitive global reports per hazard.
    selected = []
    per_type = {}
    for event in events:
        if event["scope"] == "global":
            topic = event["hazard"]
            if per_type.get(topic, 0) >= 24:
                continue
            per_type[topic] = per_type.get(topic, 0) + 1
        selected.append(event)
    return {
        "region": region,
        "lat": lat,
        "lng": lng,
        "as_of": iso(utc()),
        "weather": weather,
        "events": selected[:150],
        "sources": sources,
    }
