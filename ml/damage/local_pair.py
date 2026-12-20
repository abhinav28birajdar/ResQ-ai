"""Process a permitted, locally staged RGB pair. Outputs stay outside web routes."""

import argparse
import re
from datetime import date

import numpy as np
import rasterio

from ml.acquire import DATA, load, now, save, sha
from ml.damage.run import SIZE, VERSION, align, measure

INBOX = DATA / "incoming"
STORE = DATA.parent / "runs" / "restricted"


def resolve(directory, name):
    file = directory / name
    if file.resolve() != directory.resolve() / name or not file.is_file():
        raise ValueError("Expected a local input file")
    return file


def process(name, inbox=INBOX, store=STORE):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name):
        raise ValueError("Invalid local scene name")
    directory = inbox / name
    if directory.resolve().parent != inbox.resolve():
        raise ValueError("Use an ordinary local directory")
    manifest = resolve(directory, "manifest.json")
    if manifest.stat().st_size > 16000:
        raise ValueError("Oversize manifest")
    info = load(manifest)
    if info.get("permitted_local_analysis") is not True or not all(
        isinstance(info.get(k), str) and info[k].strip()
        for k in ("source", "license", "event")
    ):
        raise ValueError("Local analysis requires documented rights and provenance")
    reference = date.fromisoformat(info["event"])
    inputs = {}
    for stage in ["pre", "post"]:
        f = resolve(directory, stage + ".tif")
        meta = info[stage]
        if f.stat().st_size > 64_000_000 or sha(f) != meta["sha256"]:
            raise ValueError("Check image size and digest")
        if meta.get("observed"):
            day = date.fromisoformat(meta["observed"])
            if (stage == "pre" and day >= reference) or (
                stage == "post" and day < reference
            ):
                raise ValueError("Observation order disagrees with event")
        elif not meta.get("timing_reference"):
            raise ValueError("Missing observation or timing reference")
        with rasterio.open(f, driver="GTiff") as src:
            if (
                src.crs != rasterio.CRS.from_epsg(4326)
                or src.dtypes != ("uint8",) * 3
                or src.width * src.height > 16_000_000
                or src.nodata not in (None, 0, 255)
                or src.transform.is_degenerate
            ):
                raise ValueError("Expected geographic RGB8 with supported no-data")
        inputs[stage.upper() + "-event"] = f
    pre, post, valid, quality, transform, bounds = align(inputs)
    score, mask = measure(pre, post, valid)
    if not mask.any():
        raise ValueError("No common valid pixels")
    target = store / name
    target.mkdir(parents=True, exist_ok=False)
    dest = target / "difference.tif"
    with rasterio.open(
        dest,
        "w",
        driver="GTiff",
        height=SIZE,
        width=SIZE,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=transform,
        nodata=-1,
        compress="deflate",
    ) as dst:
        dst.write(np.where(mask, score, -1).astype("float32"), 1)
    result = {
        "source": info,
        "version": VERSION,
        "imported": now(),
        "quality": quality,
        "bounds": bounds,
        "valid_pixels": int(mask.sum()),
        "units": "mean absolute RGB change",
        "output_sha256": sha(dest),
        "review": "unvalidated, private research only",
    }
    save(target / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scene")
    report = process(parser.parse_args().scene)
    print("Private comparison saved. Valid pixels", report["valid_pixels"])
