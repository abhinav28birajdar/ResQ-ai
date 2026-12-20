"""Validation-only calibration and operating point selection, followed by held-out scoring."""

import numpy as np
import rasterio
from PIL import Image
from scipy.special import expit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_curve

from .acquire import now, sha
from .exposure import intersect
from .models import METHODS, predict


def counts(y, pred):
    return [
        int(z) for z in np.bincount(2 * y.astype(int) + pred.astype(int), minlength=4)
    ]


def summary(y, p, cut):
    if not len(y):
        return {"coverage": 0}
    tn, fp, fn, tp = counts(y, p >= cut)
    f1 = 2 * tp / max(2 * tp + fp + fn, 1)
    ix = np.minimum((10 * p).astype(int), 9)
    bins = []
    for i in range(10):
        select = ix == i
        if select.any():
            bins.append(
                {
                    "count": int(select.sum()),
                    "score": float(p[select].mean()),
                    "rate": float(y[select].mean()),
                }
            )
    ece = sum(r["count"] * abs(r["score"] - r["rate"]) for r in bins) / len(y)
    return {
        "n": len(y),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "precision": tp / max(tp + fp, 1),
        "recall": tp / max(tp + fn, 1),
        "f1": f1,
        "dice": f1,
        "iou": tp / max(tp + fn + fp, 1),
        "brier": float(np.mean((p - y) ** 2)),
        "ece": ece,
        "bins": bins,
    }


def calibrate(logits, y):
    lr = LogisticRegression(alpha=1, random_state=27).fit(logits.reshape(-1, 1), y)
    slope = max(float(lr.coef_[0, 0]), 0.00001)
    bias = float(lr.intercept_[0])
    score = expit(slope * logits + bias)
    prec, rec, cuts = precision_recall_curve(y, score)
    index = int(np.argmax((2 * prec * rec / np.maximum(prec + rec, 1.0e-8))[:-1]))
    return {"slope": slope, "bias": bias, "cut": float(cuts[index])}


def tiled_ci(y, pred, seed):
    # Block resampling preserves short range dependence within the single test scene.
    cells = []
    for y0 in range(0, len(y), 64):
        for x0 in range(0, y.shape[1], 64):
            block = np.s_[y0 : y0 + 64, x0 : x0 + 64]
            valid = y[block] < 2
            if valid.any():
                cells.append(counts(y[block][valid], pred[block][valid]))
    if len(cells) < 10:
        return None
    sample = np.random.default_rng(seed).integers(0, len(cells), size=(500, len(cells)))
    _, fp, fn, tp = np.array(cells)[sample].sum(axis=1).T
    return np.quantile(
        2 * tp / np.maximum(1, 2 * tp + fp + fn), [0.025, 0.975]
    ).tolist()


def write_layer(scene, folder, name, arr, legend, rgb):
    tmp = folder / (name + ".tif")
    with rasterio.open(
        tmp,
        "w",
        driver="GTiff",
        width=arr.shape[1],
        height=arr.shape[0],
        count=1,
        dtype="uint8",
        nodata=255,
        compress="deflate",
        transform=scene.transform,
        crs=scene.info["crs"],
    ) as f:
        f.write(arr, 1)
        f.update_tags(
            legend=legend,
            observed=scene.info["observed"],
            dataset="WorldFloodsv2 CC BY-NC 4.0",
            status="Retrospective research",
        )
    Image.fromarray(rgb).save(folder / (name + ".png"))


def layers(s, folder, p, cut, reject):
    y = s.mask
    pred = np.where(y < 2, (p >= cut).astype("uint8"), y)
    pred[reject & (y < 2)] = 2
    ycolors = np.zeros((256, 3), "uint8")
    ycolors[[0, 1, 2, 254, 255]] = [
        [205, 224, 197],
        [12, 94, 151],
        [203, 112, 42],
        [86, 143, 163],
        [47, 58, 59],
    ]
    legend = "0 land, 1 water candidate, 2 deferred, 254 permanent water, 255 excluded"
    write_layer(s, folder, "prediction", pred, legend, ycolors[pred])
    write_layer(s, folder, "truth", y, legend, ycolors[y])
    unc = 1 - np.abs(2 * p - 1)
    rgb = np.stack([35 + 210 * unc, 79 + 96 * unc, 65 - 30 * unc], -1).astype("uint8")
    rgb[y >= 2] = ycolors[y[y >= 2]]
    write_layer(
        s,
        folder,
        "uncertainty",
        np.where(y < 2, np.round(unc * 100), y).astype("uint8"),
        "0 to 100 score ambiguity, 254 permanent water, 255 excluded",
        rgb,
    )
    rgb = (
        np.clip(s.features[[2, 1, 0]].transpose(1, 2, 0), 0, 1) ** 0.85 * 255
    ).astype("uint8")
    Image.fromarray(rgb).save(folder / "optical.png")
    errors = np.where(y < 2, (p >= cut).astype("uint8") + 2 * y, y)
    ycolors[[0, 1, 2, 3]] = [
        [205, 224, 197],
        [194, 96, 23],
        [147, 48, 110],
        [12, 94, 151],
    ]
    Image.fromarray(ycolors[errors]).save(folder / "errors.png")
    return ["optical.png", "errors.png"] + [
        a + b for a in ["prediction", "truth", "uncertainty"] for b in [".tif", ".png"]
    ]


def susceptibility(scenes, cfg):
    # Restricted to coarse terrain, previous seven days of rainfall and scene coordinates.
    def features(s):
        x, y, X, Y = s.info["bounds"]
        valid = s.mask < 2
        delta, rain = s.features[7:9, valid]
        return np.stack(
            [
                delta,
                rain,
                np.full_like(delta, (x + X) / 360),
                np.full_like(delta, (y + Y) / 180),
            ],
            1,
        ), s.mask[valid]

    rng = np.random.default_rng(cfg["seed"])
    training = []
    for s in scenes:
        if s.info["split"] == "train":
            x, y = features(s)
            ids = rng.choice(len(x), min(4096, len(x)), replace=False)
            training.append((x[ids], y[ids]))
    x, y = map(np.concatenate, zip(*training))
    model = HistGradientBoostingClassifier(
        max_depth=3, max_iter=30, random_state=cfg["seed"]
    ).fit(x, y)
    a, b = features(next(s for s in scenes if s.info["split"] == "test"))
    baseline = float(np.mean((b - y.mean()) ** 2))

    def score(q):
        return float(np.mean((b - model.predict_proba(q)[:, 1]) ** 2))

    brier = score(a)
    influence = {}
    for i, key in enumerate(
        ["relative elevation", "prior precipitation", "longitude", "latitude"]
    ):
        shuffled = a.copy()
        rng.shuffle(shuffled[:, i])
        influence[key] = score(shuffled) - brier
    return {
        "target": "Observed non-permanent surface water in selected historical events",
        "horizon": "Same-day retrospective only",
        "baseline_brier": baseline,
        "boosted_brier": brier,
        "permutation_brier_delta": influence,
        "model": "Histogram gradient boosting",
        "trained_pixels": len(y),
    }


def evaluate(scenes, models, cfg, folder):
    val = [s for s in scenes if s.info["split"] == "val"]
    test = [s for s in scenes if s.info["split"] == "test"]
    if len(test) != 1:
        raise ValueError("One geographic holdout required for local profile")
    s = test[0]
    y = s.mask
    valid = y < 2
    results = []
    cases = []
    files = []
    for method in METHODS:
        model = models.get(method)
        vs = np.concatenate([predict(r, method, model)[0][r.mask < 2] for r in val])
        vy = np.concatenate([r.mask[r.mask < 2] for r in val])
        cal = calibrate(vs, vy)
        slope, bias, cut = cal["slope"], cal["bias"], cal["cut"]
        z, ms = predict(s, method, model)
        p = expit(slope * z + bias)
        score = summary(y[valid], p[valid], cut)
        results.append(
            dict(
                name=method,
                ms=round(ms, 2),
                calibration=cal,
                interval=tiled_ci(y, p >= cut, cfg["seed"]),
                **score,
            )
        )
        print(method, round(score["f1"], 4), round(score["brier"], 4), flush=True)
        if method == "Masked fusion":
            for case in (
                "all",
                "No satellite",
                "No rainfall",
                "No terrain",
                "No weighting",
                "No mask channels",
                "No calibration",
                "Stale rainfall",
                "Conflicting spectra",
            ):
                zz = (
                    z
                    if case in ("all", "No calibration")
                    else predict(s, method, model, case)[0]
                )
                q = expit(zz) if case == "No calibration" else expit(slope * zz + bias)
                threshold = (
                    float(expit((np.log(cut / max(1 - cut, 1.0e-8)) - bias) / slope))
                    if case == "No calibration"
                    else cut
                )
                reject = (np.abs(q - threshold) < 0.05) | (
                    case in ("No satellite", "Conflicting spectra")
                )
                selected = valid & ~reject
                unscreened = summary(y[valid], q[valid], threshold)
                cases.append(
                    {
                        "name": case,
                        "coverage": float(selected.sum() / valid.sum()),
                        "f1": unscreened["f1"],
                        "brier": unscreened["brier"],
                        "ece": unscreened["ece"],
                        "retained_f1": summary(y[selected], q[selected], threshold).get(
                            "f1"
                        ),
                    }
                )
                if case == "all":
                    files = layers(s, folder, q, cut, reject)
    exposure, asset_source = intersect(s, folder)
    return {
        "status": "ok",
        "hazard": "flood",
        "timestamp": now(),
        "config": cfg,
        "scenes": [r.info for r in scenes],
        "results": results,
        "robustness": cases,
        "risk": susceptibility(scenes, cfg),
        "exposure": exposure,
        "asset_source": asset_source,
        "artifacts": {name: sha(folder / name) for name in files},
    }
