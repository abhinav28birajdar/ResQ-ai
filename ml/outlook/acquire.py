"""Public model reanalysis. Fixed India city-centre reference cells, never user coordinates."""

from urllib.parse import urlencode

from ml.acquire import DATA, download, load, save
from ml.context import ERA

SITES = {
    "Guwahati": (26.19, 91.74, "train"),
    "Varanasi": (25.31, 83.01, "train"),
    "Vijayawada": (16.51, 80.61, "train"),
    "Surat": (21.20, 72.82, "validation"),
    "Pune": (18.52, 73.85, "test"),
}
ROOT = DATA / "outlook"
LICENSE = "GloFAS via Open-Meteo, Copernicus EMS, CC BY 4.0 attribution"


def validate_series(row, kind):
    field, unit = {
        "flow": ("river_discharge", "m³/s"),
        "rain": ("precipitation_sum", "mm"),
    }[kind]
    units = row.get("daily_units", {})
    if (
        units.get("time") != "iso8601"
        or units.get(field) != unit
        or row.get("utc_offset_seconds") != 0
    ):
        raise ValueError("Unexpected time basis or measurement units")
    days = row["daily"]["time"]
    if not days or days[0] != "2014-01-01" or days[-1] != "2024-12-31":
        raise ValueError("Date mismatch")


def acquire():
    for name, (latitude, longitude, split) in SITES.items():
        args = {
            "latitude": latitude,
            "longitude": longitude,
            "timezone": "GMT",
            "start_date": "2014-01-01",
            "end_date": "2024-12-31",
        }
        sources = {}
        for kind, endpoint, settings, credit in [
            (
                "flow",
                "https://flood-api.open-meteo.com/v1/flood?",
                {"daily": "river_discharge"},
                LICENSE,
            ),
            (
                "rain",
                "https://archive-api.open-meteo.com/v1/archive?",
                {"daily": "precipitation_sum", "models": "era5"},
                ERA,
            ),
        ]:
            path = ROOT / name / (kind + ".json")
            sources[kind] = download(
                endpoint + urlencode({**args, **settings}), path, credit, 500000
            )
            row = load(path)
            validate_series(row, kind)
        save(
            ROOT / name / "sources.json",
            {"sources": sources, "site": name, "split": split},
        )


if __name__ == "__main__":
    acquire()
