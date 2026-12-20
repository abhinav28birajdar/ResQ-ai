"""Registered RGB change on known SpaceNet 8 infrastructure. Research only."""

import argparse
import csv
import re
import time
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from rasterio.warp import Resampling, reproject
from scipy import fft, ndimage

from ml.acquire import load, now, save, sha

from .acquire import DATA, LICENSE, REFERENCE, acquire, pair

OUT = Path("artifacts/damage")
SIZE = 650
VERSION = "rgb-difference-3"
CHANGE = 32
LIMIT = 0.2


def register(pre, post, valid):
    """Use bounded normalized correlation of mid-scale structure after georeferencing."""
    a, b = [np.mean(x, axis=0) for x in (pre, post)]
    consistent = ndimage.binary_erosion(valid, iterations=12)

    def highpass(gray):
        return (
            ndimage.gaussian_filter(gray, 2) - ndimage.gaussian_filter(gray, 8)
        ) * consistent

    p, q = highpass(a), highpass(b)
    # Padding excludes wraparound matches across opposite image boundaries.
    shape = tuple(n + 48 for n in a.shape)
    spectrum = fft.rfft2(p, s=shape) * np.conj(fft.rfft2(q, s=shape))
    energy = float(np.sqrt(np.sum(p * p) * np.sum(q * q)))
    response = fft.irfft2(spectrum, s=shape) / max(energy, 1e-6)
    offsets = np.arange(-40, 41)
    window = response[np.ix_(offsets, offsets)]
    iy, ix = np.unravel_index(window.argmax(), window.shape)
    dy, dx = int(offsets[iy]), int(offsets[ix])
    peak = float(window.max() / max(float(response.std()), 1e-7))

    before = float(response[0, 0])
    shifted = float(window.max())
    accepted = peak >= 4 and shifted > before + 0.015 and shifted > 0.10
    if not accepted:
        dy = dx = 0
    mask = ndimage.shift(valid.astype("uint8"), (dy, dx), order=0).astype(bool) & valid
    corrected = ndimage.shift(post, (0, dy, dx), order=0)
    after = shifted if accepted else before
    quality = {
        "dx": dx,
        "dy": dy,
        "peak_z": round(peak, 3),
        "correlation_before": round(before, 4),
        "correlation_after": round(after, 4),
        "weak": after < 0.16,
        "coverage": round(float(mask.mean()), 4),
    }
    return corrected, mask, quality


def align(paths):
    with (
        rasterio.open(paths["PRE-event"]) as source,
        rasterio.open(paths["POST-event"]) as later,
    ):
        if (
            source.crs != rasterio.CRS.from_epsg(4326)
            or source.count != 3
            or later.count != 3
        ):
            raise ValueError("Expected SpaceNet geographic RGB")
        transform = source.transform @ source.transform.scale(
            source.width / SIZE, source.height / SIZE
        )
        pre = source.read(
            out_shape=(3, SIZE, SIZE), resampling=Resampling.average
        ).astype("float32")
        post = np.zeros_like(pre)
        reproject(
            source=rasterio.band(later, [1, 2, 3]),
            destination=post,
            dst_transform=transform,
            dst_crs=source.crs,
            resampling=Resampling.bilinear,
        )
        earlier_mask = source.dataset_mask(
            out_shape=(SIZE, SIZE), resampling=Resampling.average
        )
        later_mask = np.zeros((SIZE, SIZE), dtype="uint8")
        reproject(
            source=later.dataset_mask(),
            destination=later_mask,
            src_crs=later.crs,
            src_transform=later.transform,
            dst_transform=transform,
            dst_crs=source.crs,
            resampling=Resampling.nearest,
        )
        valid = (
            (earlier_mask == 255)
            & (later_mask == 255)
            & pre.any(axis=0)
            & post.any(axis=0)
        )
        pre[:, ~valid] = 0
        post[:, ~valid] = 0
        post, valid, quality = register(pre, post, valid)
        if valid.mean() < 0.1:
            raise ValueError("Insufficient common valid support")
        return pre, post, valid, quality, transform, list(source.bounds)


def measure(pre, post, valid):
    # Match scene medians before differencing. Smoothing reduces residual roof parallax.
    delta = post - pre
    offset = np.median(delta[:, valid], axis=1)
    score = np.abs(
        ndimage.gaussian_filter(delta - offset[:, None, None], sigma=(0, 1.8, 1.8))
    ).mean(axis=0)
    valid = ndimage.binary_erosion(valid, iterations=3)
    return score, valid


def geometry(wkt, kind):
    if "EMPTY" in wkt:
        return []
    groups = re.findall(r"\(([^()]+)\)", wkt)
    paths = []
    for group in groups:
        coords = [
            tuple(float(value) / 2 for value in point.split())
            for point in group.split(",")
        ]
        if len(coords) < (3 if kind == "Building" else 2) or not all(
            len(point) == 2 and all(-1 <= v <= SIZE + 1 for v in point)
            for point in coords
        ):
            raise ValueError("Bad reference geometry")
        paths.append(coords)
    return paths


def mask_for(paths, kind):
    shape = Image.new("1", (SIZE, SIZE))
    draw = ImageDraw.Draw(shape)
    if kind == "Road":
        draw.line(paths[0], fill=1, width=5)
    else:
        for i, path in enumerate(paths):
            draw.polygon(path, fill=int(i == 0))
        draw.line(paths[0], fill=1, width=5)
    return np.asarray(shape)


def display(image):
    return Image.fromarray(np.clip(image.transpose(1, 2, 0), 0, 255).astype("uint8"))


def process(row, references, index):
    files = pair(row)
    pre, post, valid, quality, transform, bounds = align(files)
    delta, valid = measure(pre, post, valid)
    change = (delta >= CHANGE) & valid
    after = display(post)
    overlay = Image.blend(after, Image.new("RGB", after.size, "#122929"), 0.34)
    reference = overlay.copy()
    layers = [ImageDraw.Draw(im) for im in (overlay, reference)]
    answers = []
    for record in references:
        kind = record["Object"]
        paths = geometry(record["Wkt_Pix"], kind)
        if not paths or record["Flooded"] not in ("True", "False"):
            continue
        mask = mask_for(paths, kind)
        pixels = mask & valid
        accepted = bool(mask.any() and pixels.sum() >= 0.7 * mask.sum())
        fraction = float(change[pixels].mean()) if accepted else None
        truth = record["Flooded"] == "True"
        guess = fraction >= LIMIT if accepted else None
        uncertain = not accepted or quality["weak"] or abs(fraction - LIMIT) < 0.05
        answers.append(
            {
                "object": kind,
                "reference": truth,
                "candidate": guess,
                "fraction": round(fraction, 5) if accepted else None,
                "uncertain": uncertain,
            }
        )
        for draw, value in zip(layers, (guess, truth), strict=True):
            color = "#aaaaaa" if value is None else "#ff974c" if value else "#a9f0d2"
            draw.line(paths[0], fill=color, width=2 if kind == "Building" else 4)
    colors = np.asarray(after).copy()
    colors[change] = (
        colors[change].astype(float) * 0.35 + np.array([255, 151, 76]) * 0.65
    ).astype("uint8")
    colors[valid & (np.abs(delta - CHANGE) < 5)] = [222, 192, 98]
    colors[~valid] = [32, 44, 51]
    for name, img in (
        ("before", display(pre)),
        ("after", after),
        ("change", Image.fromarray(colors)),
        ("impact", overlay),
        ("reference", reference),
    ):
        img.save(OUT / f"{index}-{name}.webp", quality=90)
    with rasterio.open(
        OUT / f"{index}-change.tif",
        "w",
        driver="GTiff",
        compress="deflate",
        count=1,
        dtype="uint8",
        nodata=255,
        crs="EPSG:4326",
        transform=transform,
        width=SIZE,
        height=SIZE,
    ) as dest:
        dest.write(np.where(valid, change, 255).astype("uint8"), 1)
        dest.update_tags(
            model=VERSION,
            license=LICENSE,
            meaning="1 RGB change, 0 below threshold, 255 invalid",
        )
    return {
        "id": files["annotations"].stem,
        "index": index,
        "quality": quality,
        "bounds": bounds,
        "assets": len(answers),
        "flagged": sum(a["candidate"] is True for a in answers),
        "ambiguous": sum(a["uncertain"] for a in answers),
        "change_share": round(float(change[valid].mean()), 4),
        "before": files["PRE-event"].stem,
        "after": files["POST-event"].stem,
    }, answers


def metrics(all_rows, kind):
    rows = [row for row in all_rows if row["object"] == kind]
    used = [row for row in rows if row["candidate"] is not None]
    tp = sum(row["reference"] and row["candidate"] for row in used)
    positive = sum(row["reference"] for row in used)
    called = sum(row["candidate"] for row in used)

    def ratio(a, b):
        return round(a / b, 4) if b else None

    return {
        "kind": kind,
        "total": len(rows),
        "evaluated": len(used),
        "positive": positive,
        "detected": called,
        "tp": tp,
        "precision": ratio(tp, called),
        "recall": ratio(tp, positive),
        "f1": ratio(2 * tp, called + positive),
        "all_positive_f1": ratio(2 * positive, positive + len(used)),
    }


def run(count=6):
    started = now()
    OUT.mkdir(exist_ok=True, parents=True)
    save(OUT / "state.json", {"status": "processing", "started": started})
    pairs = acquire(count)
    with (DATA / REFERENCE).open(encoding="utf-8") as f:
        labels = list(csv.DictReader(f))
    start = time.perf_counter()
    scenes = []
    observations = []
    for i, row in enumerate(pairs):
        image = Path(row["pre-event image"]).stem
        scene, answers = process(row, [x for x in labels if x["ImageId"] == image], i)
        scenes.append(scene)
        observations.extend(answers)
        print(scene["id"], scene["assets"], scene["quality"], flush=True)
    summary = {
        "status": "ok",
        "version": VERSION,
        "hazard": "flood",
        "event": "Germany · July 2021",
        "license": LICENSE,
        "generated": now(),
        "seconds": round(time.perf_counter() - start, 3),
        "scenes": scenes,
        "threshold": CHANGE,
        "feature_threshold": LIMIT,
        "infrastructure": [
            metrics(observations, kind) for kind in ("Building", "Road")
        ],
        "files": load(DATA / "acquisition.json"),
        "reference_sha256": sha(DATA / REFERENCE),
    }
    print(summary["infrastructure"])
    save(OUT / "summary.json", summary)
    save(OUT / "state.json", {"status": "ok", "started": started, "finished": now()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs", type=int, default=6)
    args = parser.parse_args()
    try:
        run(args.pairs)
    except Exception as exc:
        save(
            OUT / "state.json",
            {"status": "failed", "kind": type(exc).__name__, "finished": now()},
        )
        raise
