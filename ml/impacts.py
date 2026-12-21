"""Retrospective severity benchmark on aggregated Indian flood inventory records."""

import csv
from collections import Counter
from datetime import datetime
from time import perf_counter

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from threadpoolctl import threadpool_limits

from ml.acquire import DATA, OUT, download, now, save
from ml.outlook.run import scores
from ml.publishing import publication

FILE = DATA / "impacts" / "India_Flood_Inventory_v3.csv"
URL = (
    "https://zenodo.org/records/11275211/files/India_Flood_Inventory_v3.csv?download=1"
)
CREDIT = "M. Saharia, IIT Delhi, IFI-Impacts v3 (2024). DOI 10.5281/zenodo.11275211, CC BY 4.0"
DIGEST = "ef9ab2cd0db7bf917dcc22c7cb094ec599f5013ef1b96ba525d816f26ff1b108"
VALIDATION = {"8", "18", "32"}
TEST = {"27"}
VARIABLES = [
    "District count",
    "Duration in days",
    "Month sine",
    "Month cosine",
    "Rain mentioned",
    "Flash flood mentioned",
    "Landslide mentioned",
]
CONFIG = {
    "random_state": 27,
    "learning_rate": 0.06,
    "max_iter": 60,
    "max_leaf_nodes": 5,
    "min_samples_leaf": 30,
    "l2_regularization": 2,
    "early_stopping": False,
}


def split(code, start, end):
    if not code.isdigit() or end < start:
        return None
    if code in TEST:
        return "test" if start.year >= 2016 and end.year <= 2023 else None
    if code in VALIDATION:
        return "validation" if start.year >= 2011 and end.year <= 2015 else None
    return "train" if start.year >= 1967 and end.year <= 2010 else None


def features(row, start, end):
    districts = {
        s.strip() for s in row["District_LGD_Codes"].split(",") if s.strip().isdigit()
    }
    if not districts:
        return None
    angle = start.month * 2 * np.pi / 12
    text = row["Main Cause"].casefold()
    return [
        len(districts),
        (end - start).days + 1,
        np.sin(angle),
        np.cos(angle),
        int("rain" in text),
        int("flash" in text),
        int("landslide" in text),
    ]


def label(value):
    if not value.isdigit() or int(value) <= 0:
        return None
    return int(int(value) >= 5)


def prepare(rows):
    groups = {k: [] for k in ("train", "validation", "test")}
    omitted = Counter()
    ids = set()
    for r in rows:
        if not r["UEI"] or r["UEI"] in ids:
            raise ValueError("Missing or repeated event ID")
        ids.add(r["UEI"])
        y = label(r["Human fatality"])
        if y is None:
            omitted["no_positive_count"] += 1
            continue
        try:
            a, b = (
                datetime.strptime(r[k], "%d-%m-%Y %H:%M").date()
                for k in ("Start Date", "End Date")
            )
        except ValueError:
            omitted["date"] += 1
            continue
        key = split(r["State_Codes"], a, b)
        if not key:
            omitted["outside_split"] += 1
            continue
        x = features(r, a, b)
        if not x:
            omitted["missing_district"] += 1
            continue
        groups[key].append((x, y))
    data = {}
    for key, items in groups.items():
        if {y for _, y in items} != {0, 1}:
            raise ValueError("Each split needs both outcome classes")
        data[key] = (
            np.asarray([x for x, _ in items]),
            np.asarray([y for _, y in items]),
        )
    return data, dict(omitted)


def evaluate():
    source = download(URL, FILE, CREDIT, 2200000)
    if source["sha256"] != DIGEST:
        raise ValueError("Unexpected IFI revision")
    start = perf_counter()
    with FILE.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    groups, omitted = prepare(rows)
    x, y = groups["train"]
    xv, yv = groups["validation"]
    xt, yt = groups["test"]
    model = HistGradientBoostingClassifier(**CONFIG).fit(x, y)
    pv = model.predict_proba(xv)[:, 1]
    cut = max(np.arange(0.05, 1, 0.05), key=lambda t: scores(yv, pv, t)["f1"])
    importance = permutation_importance(
        model, xv, yv, scoring="neg_brier_score", random_state=27, n_repeats=6, n_jobs=1
    )
    pred = model.predict_proba(xt)[:, 1]
    return {
        "status": "ok",
        "hazard": "flood",
        "version": "ifi-v3-conditional-1",
        "timestamp": now(),
        "source": source,
        "seconds": round(perf_counter() - start, 3),
        "configuration": CONFIG,
        "threshold_count": 5,
        "rows": len(rows),
        "omitted": omitted,
        "splits": {
            k: {"n": len(v), "positive": int(v.sum())} for k, (_, v) in groups.items()
        },
        "windows": {
            "train": "Other single states, 1967–2010",
            "validation": "Assam, Rajasthan and Kerala, 2011–2015",
            "test": "Maharashtra, 2016–2023",
        },
        "baseline": scores(yt, np.full(len(yt), y.mean()), 0.5),
        "validation": scores(yv, pv, cut),
        "test": scores(yt, pred, cut),
        "importance": dict(
            zip(VARIABLES, importance.importances_mean.round(6).tolist(), strict=True)
        ),
        "limitations": "Positive recorded deaths only. Event-end description, no forecasting. Changes in reporting affect results. No local report or operational priority data.",
    }


if __name__ == "__main__":
    with publication(OUT / "impacts.json"), threadpool_limits(limits=2):
        report = evaluate()
        save(OUT / "impacts.json", report)
    print(report["splits"], report["omitted"])
    print("Historical prevalence", report["baseline"])
    print("Boosted", report["test"])
