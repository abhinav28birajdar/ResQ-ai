"""Public environmental inputs. No incident identifiers, device coordinates or credentials."""

import json
from datetime import datetime, timedelta
from urllib.parse import urlencode

import numpy as np
from rasterio.warp import transform

from .acquire import DATA, MORE, SMALL, download, load

GRID = 8
GLO = "Copernicus DEM GLO-90 / Open-Meteo CC BY 4.0"
ERA = "ECMWF ERA5 via Open-Meteo CC BY 4.0"
SOURCE = "Copernicus Emergency Management Service (© 2020 European Union), [EMSR438] Ukerewe (AOI06) Delineation Map"
VECTOR = "https://cems-mapping-website.s3.eu-west-1.amazonaws.com/static/activations/EMSR438/EMSR438_AOI06_DEL_PRODUCT_r1_RTP01_v1_vector.zip"


def fetch_environment(key):
    base = DATA / key
    meta = load(base / "scene.json")
    bbox = json.loads(meta["bounds"])
    crs = meta["crs"]
    x, y, X, Y = bbox
    datestr = datetime.fromisoformat(meta["s2_date"]).date()
    lon, lat = transform(crs, "EPSG:4326", [(x + X) / 2], [(y + Y) / 2])
    params = urlencode(
        {
            "latitude": round(lat[0], 5),
            "longitude": round(lon[0], 5),
            "start_date": datestr - timedelta(days=7),
            "end_date": datestr - timedelta(days=1),
            "daily": "precipitation_sum",
            "timezone": "UTC",
            "models": "era5",
        }
    )
    download(
        "https://archive-api.open-meteo.com/v1/archive?" + params,
        base / "weather.json",
        ERA,
        100000,
    )
    xx, yy = np.meshgrid(np.linspace(x, X, GRID), np.linspace(Y, y, GRID))
    lon, lat = transform(crs, "EPSG:4326", xx.ravel().tolist(), yy.ravel().tolist())

    def pack(points):
        return ",".join(f"{n:.5f}" for n in points)

    params = urlencode({"latitude": pack(lat), "longitude": pack(lon)}, safe=",")
    download(
        "https://api.open-meteo.com/v1/elevation?" + params,
        base / "terrain.json",
        GLO,
        100000,
    )


def fetch_assets():
    return download(VECTOR, DATA / SMALL[-1] / "vector.zip", SOURCE, 10000000)


if __name__ == "__main__":
    for scene in SMALL + MORE:
        fetch_environment(scene)
    fetch_assets()
