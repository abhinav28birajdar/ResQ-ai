"""Pinned WorldFloodsv2 acquisition. No credentials or per-user cache."""

import csv
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "ml/data"
OUT = ROOT / "artifacts/research"
REVISION = "1f3faa2989e69930ac31d5c0a79fd224461123f8"
BASE = "https://huggingface.co/datasets/isp-uv-es/WorldFloodsv2"
URL = BASE + "/resolve/" + REVISION + "/"
SMALL = [
    "EMSR429_AOI09_DEL_MONIT01",
    "EMSR385_AOI08_GRA_PRODUCT",
    "EMSR358_AOI01_FEP_PRODUCT",
    "EMSR438_AOI06_DEL_PRODUCT",
]
MORE = [
    "EMSR357_AOI05_GRA_PRODUCT",
    "EMSR352_AOI03_GRA_PRODUCT",
    "EMSR324_08COURSAN_GRA_v1",
    "EMSR260_07CAMPOGALLIANO_DEL_MONIT01_v1",
    "EMSR410_AOI01_DEL_PRODUCT",
    "EMSR392_AOI01_DEL_MONIT03",
]


def now():
    return datetime.now(UTC).isoformat()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(obj, indent=2, allow_nan=False, ensure_ascii=False), encoding="utf-8"
    )
    tmp.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def download(url, dest, license, limit=65_000_000):
    """Reuse verified local files. Resume only if server confirms byte range."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = dest.with_suffix(dest.suffix + ".meta")
    partial = dest.with_suffix(dest.suffix + ".part")
    if info.exists() and dest.exists():
        meta = load(info)
        if meta["source"] == url and meta["sha256"] == sha(dest):
            return meta
    print("Downloading", dest.name, dest.parent.name, flush=True)
    for attempt in range(3):
        size = partial.stat().st_size if partial.exists() else 0
        headers = {"User-Agent": "ResQ-local-flood-research/1.0"}
        if size:
            headers["Range"] = f"bytes={size}-"
        try:
            with urlopen(Request(url, headers=headers), timeout=40) as response:
                if response.status == 200:
                    size = 0
                elif response.status != 206 or not response.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {size}-"):
                    raise ValueError("Unexpected range")
                expected = int(response.headers.get("Content-Length", 0)) + size
                if expected > limit:
                    raise ValueError(f"{dest.name} exceeds {limit}")
                with partial.open("ab" if size else "wb") as out:
                    while block := response.read(128 * 1024):
                        if out.tell() + len(block) > limit:
                            raise ValueError("Response too large")
                        out.write(block)
                    if expected > size and expected != out.tell():
                        raise OSError("Truncated download")
            if dest.suffix == ".json":
                try:
                    payload = load(partial)
                    if "remark" in payload or "error" in payload:
                        raise ValueError("provider refused request")
                except ValueError as e:
                    partial.write_bytes(b"")
                    raise OSError("Invalid JSON payload") from e
            if dest.suffix == ".tif":
                with partial.open("rb") as f:
                    if f.read(4) not in [b"II*\0", b"MM\0*"]:
                        raise ValueError("TIFF header mismatch")
            partial.replace(dest)
            meta = {
                "source": url,
                "acquired": now(),
                "sha256": sha(dest),
                "bytes": dest.stat().st_size,
                "license": license,
            }
            save(info, meta)
            return meta
        except OSError as err:
            print(type(err).__name__, getattr(err, "code", ""), flush=True)
            if attempt == 2 or isinstance(err, HTTPError) and err.code in [403, 404]:
                raise
            time.sleep(2**attempt)


def acquire(ids=SMALL):
    license = "WorldFloodsv2 CC BY-NC 4.0"
    metadata = DATA / "dataset_metadata.csv"
    download(URL + "dataset_metadata.csv", metadata, license)
    with metadata.open(encoding="utf-8") as f:
        rows = {r["event id"]: r for r in csv.DictReader(f)}
    for key in ids:
        row = rows[key]
        base = DATA / key
        for kind in ["gt", "PERMANENTWATERJRC", "S2"]:
            link = URL + f"{row['split']}/{kind}/{key}.tif"
            download(link, base / (kind + ".tif"), license)
        save(base / "scene.json", row)


if __name__ == "__main__":
    acquire()
