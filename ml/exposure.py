"""Read reference features only after segmentation and apply a raster intersection."""

import json
from zipfile import ZipFile

import rasterio
from rasterio.errors import WindowError
from rasterio.features import geometry_mask, geometry_window, is_valid_geom
from rasterio.warp import transform_geom

from .acquire import DATA, SMALL, load, sha
from .context import SOURCE, VECTOR


def intersect(scene, folder):
    if scene.info["id"] != SMALL[-1]:
        raise ValueError("Mismatched infrastructure coverage")
    base = DATA / scene.info["id"]
    meta = load(base / "vector.zip.meta")
    if meta["sha256"] != sha(base / "vector.zip") or meta["source"] != VECTOR:
        raise ValueError("Reference geometry source mismatch")
    summary = {}
    with (
        ZipFile(base / "vector.zip") as archive,
        rasterio.open(folder / "prediction.tif") as prediction,
    ):
        for label, layer in [
            ("built-up polygons", "builtUpA"),
            ("road segments", "transportationL"),
        ]:
            file = archive.getinfo(f"{scene.info['id']}_{layer}_r1_v1.json")
            if file.file_size > 10_000_000:
                raise ValueError("Unexpected vector size")
            data = json.loads(archive.read(file))
            if not data["crs"]["properties"]["name"].endswith("CRS84"):
                raise ValueError("Unknown reference CRS")
            overlap = unscored = invalid = 0
            for f in data["features"]:
                shape = f.get("geometry")
                if (
                    not shape
                    or not is_valid_geom(shape)
                    or shape["type"]
                    not in ("Polygon", "LineString", "MultiPolygon", "MultiLineString")
                ):
                    invalid += 1
                    continue
                transformed = transform_geom("EPSG:4326", scene.info["crs"], shape)
                try:
                    window = geometry_window(prediction, [transformed])
                except WindowError:
                    unscored += 1
                    continue
                patch = prediction.read(1, window=window)
                touched = geometry_mask(
                    [transformed],
                    patch.shape,
                    prediction.window_transform(window),
                    invert=True,
                    all_touched=True,
                )
                pixels = patch[touched]
                overlap += int((pixels == 1).any())
                unscored += int(not (pixels < 2).any())
            summary[label] = {
                "mapped": len(data["features"]),
                "overlap": overlap,
                "unscored": unscored,
                "invalid": invalid,
            }
    return summary, {**meta, "license": SOURCE, "used_as": "post-hoc comparison only"}
