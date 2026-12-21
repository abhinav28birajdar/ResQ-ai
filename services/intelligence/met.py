"""MET Norway Locationforecast. Aggregate full UTC days from six-hour intervals."""

import json
from datetime import timedelta

from .feeds import instant, iso, number

NAME = "MET Norway"
PAGE = "https://api.met.no/weatherapi/locationforecast/2.0/documentation"
URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
AGENT = "ResQ-AI/1.0 (https://github.com/abhinav28birajdar/ResQ-ai)"
HOUR = timedelta(hours=1)


async def download(client, coords, previous):
    headers = {"User-Agent": AGENT}
    if previous and previous.get("modified"):
        headers["If-Modified-Since"] = previous["modified"]
    async with client.stream(
        "GET", URL, params=dict(zip(("lat", "lon"), coords)), headers=headers
    ) as response:
        if response.status_code == 304 and previous:
            return previous["data"], response.headers
        response.raise_for_status()
        raw = bytearray()
        async for chunk in response.aiter_bytes(32768):
            raw.extend(chunk)
            if len(raw) > 1000000:
                raise ValueError("Oversized MET response")
        doc = json.loads(raw)["properties"]
        units = doc["meta"]["units"]
        required = {
            "air_temperature": "celsius",
            "relative_humidity": "%",
            "wind_speed": "m/s",
            "precipitation_amount": "mm",
        }
        if any(units.get(k) != v for k, v in required.items()):
            raise ValueError("Unexpected forecast units")
        return doc, response.headers


def interval(data, hours):
    period = data[f"next_{hours}_hours"]
    symbol = period["summary"]["symbol_code"].split("_")[0]
    code = {"clearsky": 0, "fair": 1, "partlycloudy": 2, "cloudy": 3, "fog": 45}.get(
        symbol, -1
    )
    if "thunder" in symbol:
        code = 95
    elif "snow" in symbol or "sleet" in symbol:
        code = 73
    elif "rain" in symbol:
        code = (
            65
            if symbol.startswith("heavy")
            else 61
            if symbol.startswith("light")
            else 63
        )
    amount = number(period["details"]["precipitation_amount"])
    if amount < 0:
        raise ValueError("Negative rainfall")
    return code, amount


def forecast(doc, at):
    start = at.replace(minute=0, second=0, microsecond=0)
    series = {instant(entry["time"]): entry["data"] for entry in doc["timeseries"]}

    def details(t):
        return series[t]["instant"]["details"]

    def temperature(t):
        return number(details(t)["air_temperature"])

    hourly = []
    for i in range(24):
        t = start + i * HOUR
        code, rain = interval(series[t], 1)
        hourly.append(
            {
                "time": iso(t),
                "temperature": temperature(t),
                "code": code,
                "rain_chance": None,
                "rain_mm": rain,
            }
        )
    day = start.replace(hour=0) + 24 * HOUR
    daily = []
    for i in range(7):
        t = day + 24 * i * HOUR
        stamps = [t + k * HOUR for k in (0, 6, 12, 18)]
        if not all("next_6_hours" in series.get(s, {}) for s in stamps):
            break
        periods = [interval(series[s], 6) for s in stamps]
        temps = [temperature(s) for s in stamps]
        daily.append(
            {
                "date": t.date().isoformat(),
                "low": min(temps),
                "high": max(temps),
                "code": max(x[0] for x in periods),
                "rain_chance": None,
                "rain_mm": round(sum(x[1] for x in periods), 2),
            }
        )
    current = details(start)
    sym = series[start]["next_1_hours"]["summary"]["symbol_code"]
    return {
        **hourly[0],
        "feels_like": None,
        "humidity": number(current["relative_humidity"]),
        "wind_kph": round(number(current["wind_speed"]) * 3.6, 1),
        "is_day": not sym.endswith("_night") if "_" in sym else 1 <= start.hour < 13,
        "hourly": hourly,
        "daily": daily,
        "window": "UTC",
    }
