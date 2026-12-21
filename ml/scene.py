"""Scene splits are checked before any patch generation. Masks never enter predictors."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import combinations

import numpy as np
import rasterio as rio
from rasterio import Affine
from rasterio.warp import transform_bounds
from scipy.ndimage import map_coordinates

from .acquire import DATA, load, sha
from .context import GRID


@dataclass
class Scene:
    features: np.ndarray
    mask: np.ndarray
    transform: Affine
    info: dict


def output_bounds(crs, geo, height, width):
    """Return the actual output grid footprint after trimming odd source dimensions."""
    local = rio.transform.array_bounds(height, width, geo)
    return list(transform_bounds(crs, "EPSG:4326", *local))


def bounds(row):
    return transform_bounds(row["crs"], "EPSG:4326", *json.loads(row["bounds"]))


def split_check(rows):
    if {r["split"] for r in rows} != {"train", "val", "test"}:
        raise ValueError("All three splits required")
    for a, b in combinations(rows, 2):
        if a["event id"] == b["event id"]:
            raise ValueError("Duplicate image")
        if a["split"] == b["split"]:
            continue
        if a["ems_code"] == b["ems_code"]:
            raise ValueError("Event leakage")
        x, y, X, Y = bounds(a)
        u, v, U, V = bounds(b)
        if min(X, U) + 0.5 >= max(x, u) and min(Y, V) + 0.5 >= max(y, v):
            raise ValueError("Geographic overlap or insufficient buffer")
    end = max(
        max(r["s2_date"], r["satellite date"]) for r in rows if r["split"] != "test"
    )
    start = min(r["s2_date"] for r in rows if r["split"] == "test")
    if end >= start:
        raise ValueError("Future observation")


def assert_grid(src, ref):
    if src.shape != ref.shape or src.crs != ref.crs or src.transform != ref.transform:
        raise ValueError("Unaligned raster")


def weather(payload, when):
    dates = [(when.date() - timedelta(days=d)).isoformat() for d in range(7, 0, -1)]
    if (
        payload["daily"]["time"] != dates
        or payload["daily_units"]["precipitation_sum"] != "mm"
        or payload["utc_offset_seconds"] != 0
    ):
        raise ValueError("Weather timing or units")
    rain = np.asarray(payload["daily"]["precipitation_sum"], dtype="float32")
    if len(rain) != 7 or not np.isfinite(rain).all() or rain.min() < 0:
        raise ValueError("Incomplete rainfall")
    return float(rain.sum()), (when.hour + when.minute / 60) / 24


def make_mask(cloud, water, jrc, valid):
    if (
        not np.isin(cloud, [0, 1, 2]).all()
        or not np.isin(water, [0, 1, 2]).all()
        or not np.isin(jrc, [0, 1, 2, 3]).all()
    ):
        raise ValueError("Unknown label code")
    y = np.where(valid & (cloud == 1) & (water > 0), water - 1, 255).astype("uint8")
    y[(jrc == 3) & valid & (cloud == 1) & (water > 0)] = 254
    return y


def scene(row, step):
    key = row["event id"]
    base = DATA / key
    manifest = {}
    for f in [
        "S2.tif",
        "gt.tif",
        "PERMANENTWATERJRC.tif",
        "weather.json",
        "terrain.json",
    ]:
        meta = load(base / (f + ".meta"))
        if meta["sha256"] != sha(base / f):
            raise ValueError(f"Checksum mismatch {key}/{f}")
        manifest[f] = meta
    with (
        rio.open(base / "S2.tif") as s,
        rio.open(base / "gt.tif") as g,
        rio.open(base / "PERMANENTWATERJRC.tif") as j,
    ):
        assert_grid(s, g)
        assert_grid(s, j)
        if (
            s.crs.to_string() != row["crs"]
            or not np.allclose(s.bounds, json.loads(row["bounds"]), rtol=0, atol=12)
            or s.res != (10.0, 10.0)
        ):
            raise ValueError("Inconsistent metadata " + key)
        if s.count < 13 or g.count != 2 or s.width * s.height > 10_000_000:
            raise ValueError("Unrecognized scene layout or excessive dimensions")
        h, w = s.height // step, s.width // step
        args = {
            "window": rio.windows.Window(0, 0, w * step, h * step),
            "out_shape": (h, w),
        }
        raw = s.read(
            [2, 3, 4, 8, 12, 13],
            out_dtype="float32",
            resampling=rio.enums.Resampling.average,
            **args,
        )
        cloud, water = g.read(**args)
        permanent = j.read(1, **args)
        geo = s.transform @ Affine.scale(step)
    # WorldFloodsv2 Sentinel-2 scaled reflectance, excluding cloud probabilities and quality bands.
    valid = (
        np.isfinite(raw).all(axis=0) & (raw.min(axis=0) >= 0) & (raw.max(axis=0) > 0)
    )
    y = make_mask(cloud, water, permanent, valid)
    idx = (raw[1] - raw[4]) / np.maximum(raw[1] + raw[4], 1.0)
    raw = np.clip(raw / 3500, 0.0, 2.0)
    raw[:, ~valid] = 0
    idx[~valid] = 0
    when = datetime.fromisoformat(row["s2_date"])
    rain, age = weather(load(base / "weather.json"), when)
    terrain = np.asarray(
        load(base / "terrain.json")["elevation"], dtype="float32"
    ).reshape(GRID, GRID)
    if not np.isfinite(terrain).all():
        raise ValueError("Invalid terrain")
    # Sample the same UTM lattice as the request, with half-pixel center offset.
    l, b, r, t = json.loads(row["bounds"])
    yy = (t - geo.f - (np.arange(h) + 0.5) * geo.e) * (GRID - 1) / (t - b)
    xx = (geo.c - l + (np.arange(w) + 0.5) * geo.a) * (GRID - 1) / (r - l)
    dem = map_coordinates(
        terrain, np.meshgrid(yy, xx, indexing="ij"), order=1, mode="nearest"
    )
    delta = ((dem - np.median(dem)) / 25).clip(-2, 2)
    precip = np.full_like(idx, np.log1p(rain) / 5)
    age_map = np.full_like(idx, age)
    quality = np.clip(1 - (raw.max(0) - 0.8), 0.05, 1)
    features = np.concatenate(
        [raw, np.stack([idx, delta, precip, age_map, quality])]
    ).astype("float32", copy=False)
    info = {
        "id": key,
        "event": row["ems_code"],
        "observed": row["s2_date"],
        "reference": row["satellite date"],
        "split": row["split"],
        "crs": row["crs"],
        "width": w,
        "height": h,
        "bounds": list(bounds(row)),
        "output_bounds": output_bounds(row["crs"], geo, h, w),
        "grid_m": step * 10,
        "valid": int((y < 2).sum()),
        "water": int((y == 1).sum()),
        "permanent": int((y == 254).sum()),
        "excluded": int((y == 255).sum()),
        "rain_mm": round(rain, 2),
        "rain_age_days": round(age, 3),
        "sources": manifest,
    }
    if not info["valid"]:
        raise ValueError("No valid labels")
    return Scene(features, y, geo, info)


def prepare(keys, step):
    rows = [load(DATA / k / "scene.json") for k in keys]
    if any(k != r["event id"] for k, r in zip(keys, rows)):
        raise ValueError("Scene identifier mismatch")
    split_check(rows)
    with rio.Env(GDAL_CACHEMAX=32 * 1024 * 1024):
        return [scene(r, step) for r in rows]
