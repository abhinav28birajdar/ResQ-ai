"""Acquire bounded, official SpaceNet 8 Germany public training files."""

import csv
import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ml.acquire import download, save

DATA = Path("ml/data/sn8-germany")
PUBLIC = "https://spacenet-dataset.s3.amazonaws.com/spacenet/SN8_floods/"
BASE = PUBLIC + "Germany_Training_Public/"
MAPPING = "Germany_Training_Public_label_image_mapping.csv"
REFERENCE = "Germany_Training_Public_reference.csv"
LICENSE = (
    "SpaceNet Partners, SpaceNet 8, Maxar, © OpenStreetMap contributors. CC BY-SA 4.0"
)


def path_for(kind, filename):
    if not re.fullmatch(r"[A-Za-z0-9_]+\.(?:tif|geojson)", filename):
        raise ValueError("Unexpected catalogue path")
    return DATA / kind / filename


def pair(row):
    return {
        kind: path_for(kind, row[field])
        for kind, field in (
            ("PRE-event", "pre-event image"),
            ("POST-event", "post-event image 1"),
            ("annotations", "label"),
        )
    }


def one(row):
    result = {"tile": Path(row["label"]).stem}
    for kind, path in pair(row).items():
        result[kind] = download(
            BASE + kind + "/" + path.name, path, LICENSE, 15_000_000
        )
    return result


def acquire(count=6):
    if not 1 <= count <= 20:
        raise ValueError("Select 1 to 20 development chips")
    DATA.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(DATA).free < 1_000_000_000:
        raise RuntimeError("Need 1 GB free disk")
    download(BASE + MAPPING, DATA / MAPPING, LICENSE, 100_000)
    download(BASE + REFERENCE, DATA / REFERENCE, LICENSE, 3_000_000)
    download(PUBLIC + "resolutions.txt", DATA / "resolutions.txt", LICENSE, 10_000)
    with (DATA / MAPPING).open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))[:count]
    with ThreadPoolExecutor(max_workers=2) as pool:
        manifest = list(pool.map(one, rows))
    save(DATA / "acquisition.json", manifest)
    return rows


if __name__ == "__main__":
    print(json.dumps(acquire()))
