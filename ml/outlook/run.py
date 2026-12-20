"""A one-day hindcast of simulated high flow, independent of reports and the segmentation study."""

from datetime import date
from time import perf_counter

import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import brier_score_loss, precision_recall_fscore_support
from threadpoolctl import threadpool_limits

from ml.acquire import OUT, load, now, save, sha

from .acquire import ROOT, SITES, acquire

WINDOW = {"train": (2018, 2020), "validation": (2021, 2022), "test": (2023, 2024)}
LABELS = [
    "Discharge relative to historical P95",
    "One-day change",
    "Three-day change",
    "Rainfall yesterday",
    "Seven-day rainfall",
    "Annual cycle (sine)",
    "Annual cycle (cosine)",
    "Elevation",
    "Latitude",
    "Longitude",
]
CONFIG = {
    "learning_rate": 0.065,
    "max_iter": 90,
    "max_leaf_nodes": 7,
    "min_samples_leaf": 30,
    "l2_regularization": 1,
    "early_stopping": False,
    "random_state": 27,
}


def features(q, rain, index, scale, day, elevation, lat, lon):
    last = q[index - 1]
    angle = 2 * np.pi * day / 365.25
    return [
        last / scale,
        (last - q[index - 2]) / scale,
        (last - q[index - 4]) / scale,
        rain[index - 1],
        rain[index - 7 : index].sum(),
        np.sin(angle),
        np.cos(angle),
        elevation,
        lat,
        lon,
    ]


def dataset():
    groups = {k: [] for k in WINDOW}
    manifest = []
    for name, (lat, lon, role) in SITES.items():
        site = ROOT / name
        meta = load(site / "sources.json")
        for field, info in meta["sources"].items():
            if sha(site / (field + ".json")) != info["sha256"]:
                raise ValueError("Source checksum changed")
        flow = load(site / "flow.json")
        weather = load(site / "rain.json")
        dates = flow["daily"]["time"]
        if dates != weather["daily"]["time"] or not np.all(
            np.diff(np.array(dates, dtype="datetime64[D]")).astype(int) == 1
        ):
            raise ValueError("Weather and river series are not aligned")
        q = np.asarray(flow["daily"]["river_discharge"], float)
        rain = np.asarray(weather["daily"]["precipitation_sum"], float)
        if len(q) != len(dates) or len(rain) != len(dates):
            raise ValueError("Truncated record")
        dates = [date.fromisoformat(s) for s in dates]
        prior = q[[d.year <= 2017 for d in dates]]
        if np.isfinite(prior).sum() < 1400:
            raise ValueError("Insufficient historical reference")
        scale = float(np.nanquantile(prior, 0.95))
        if scale <= 0:
            raise ValueError("Unusable discharge reference")
        first, last = WINDOW[role]
        records = []
        for index, d in enumerate(dates):
            if not first <= d.year <= last:
                continue
            vector = features(
                q,
                rain,
                index,
                scale,
                d.timetuple().tm_yday,
                weather["elevation"],
                lat,
                lon,
            )
            if np.all(np.isfinite([q[index], *vector])):
                records.append((vector, int(q[index] > scale), d.isoformat()))
        if not records:
            raise ValueError("No valid days")
        groups[role].extend(records)
        meta.update(
            first=records[0][2],
            last=records[-1][2],
            scored=len(records),
            positive=sum(v[1] for v in records),
            reference_m3s=round(scale, 3),
            flow_point=[flow["latitude"], flow["longitude"]],
            rain_point=[weather["latitude"], weather["longitude"]],
            elevation_m=weather["elevation"],
        )
        manifest.append(meta)
    return {
        k: (
            np.array([r[0] for r in v]),
            np.asarray([r[1] for r in v]),
            [r[2] for r in v],
        )
        for k, v in groups.items()
    }, manifest


def scores(y, p, cut):
    precision, recall, f1, _ = precision_recall_fscore_support(
        y, p >= cut, average="binary", zero_division=0
    )
    return {
        "precision": round(float(precision), 5),
        "recall": round(float(recall), 5),
        "f1": round(float(f1), 5),
        "brier": round(float(brier_score_loss(y, p)), 6),
        "threshold": round(float(cut), 4),
    }


def compute():
    started = perf_counter()
    groups, manifest = dataset()
    x, y, _ = groups["train"]
    xv, yv, _ = groups["validation"]
    xt, yt, dates = groups["test"]
    model = HistGradientBoostingClassifier(**CONFIG).fit(x, y)
    pv = model.predict_proba(xv)[:, 1]
    cut = max(np.arange(0.05, 1, 0.05), key=lambda t: scores(yv, pv, t)["f1"])
    pred = model.predict_proba(xt)[:, 1]
    baseline = (xt[:, 0] > 1).astype(float)
    attribution = permutation_importance(
        model, xv, yv, n_repeats=4, random_state=27, scoring="neg_brier_score", n_jobs=1
    )
    return {
        "status": "ok",
        "version": "p95-day-1",
        "timestamp": now(),
        "sklearn": sklearn.__version__,
        "seconds": round(perf_counter() - started, 3),
        "configuration": CONFIG,
        "sites": manifest,
        "test": scores(yt, pred, cut),
        "validation": scores(yv, pv, cut),
        "persistence": scores(yt, baseline, 0.5),
        "importance": dict(
            zip(LABELS, attribution.importances_mean.round(6).tolist(), strict=True)
        ),
        "series": [
            {"date": day, "high": int(observed), "score": round(float(p), 6)}
            for day, observed, p in zip(dates, yt, pred, strict=True)
        ],
    }


if __name__ == "__main__":
    acquire()
    with threadpool_limits(limits=2):
        output = compute()
    save(OUT / "outlook.json", output)
    print(
        "Pune higher-flow days",
        output["sites"][-1]["positive"],
        "of",
        len(output["series"]),
    )
    print("Persistence", output["persistence"])
    print("Boosted", output["test"])
