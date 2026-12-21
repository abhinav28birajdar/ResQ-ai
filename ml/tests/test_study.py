import json
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
import torch

from ml.acquire import DATA, OUT, SMALL, load, sha
from ml.evaluate import summary
from ml.models import METHODS, inputs, network, predict
from ml.scene import assert_grid, make_mask, scene, split_check, weather


def row(code, split, x=0, date="2019-03-02T00:00:00+00:00"):
    return {
        "event id": code,
        "ems_code": code,
        "split": split,
        "s2_date": date,
        "satellite date": date,
        "crs": "EPSG:4326",
        "bounds": json.dumps([x, 30, x + 0.01, 30.1]),
    }


def test_t07_scene_split_guards_before_patches():
    splits = [
        row("A", "train"),
        row("B", "val", x=1),
        row("C", "test", 2, "2020-01-01T00:00:00+00:00"),
    ]
    split_check(splits)
    with pytest.raises(ValueError, match="Event leakage"):
        split_check([*splits[:2], {**splits[2], "ems_code": "A"}])
    with pytest.raises(ValueError, match="Geographic"):
        split_check([*splits[:2], {**splits[2], "bounds": splits[1]["bounds"]}])
    with pytest.raises(ValueError, match="Future"):
        split_check([*splits[:2], row("D", "test", 2)])


def test_t07_cloud_and_permanent_are_not_land():
    y = make_mask(
        np.array([1, 1, 2, 1, 1, 1]),
        np.array([1, 2, 2, 2, 0, 1]),
        np.array([0, 1, 2, 3, 2, 0]),
        np.array([1, 1, 1, 1, 1, 0], bool),
    )
    assert y.tolist() == [0, 1, 255, 254, 255, 255]


def test_t07_source_loss_and_staleness():
    v = torch.ones((2, 11, 4, 4))
    dropped = inputs(v, "Masked fusion", "No satellite")
    assert (
        not dropped[:, :7].any()
        and not dropped[:, 9].any()
        and not dropped[:, 13].any()
    )
    rainless = inputs(v, "Masked fusion", "No rainfall")
    assert not rainless[:, [8, 11, 12]].any()
    assert (
        inputs(v, "Masked fusion", "Stale rainfall")[:, 8]
        < inputs(v, "Masked fusion")[:, 8]
    ).all()


def test_t07_grid_and_rainfall_dates():
    a = SimpleNamespace(
        shape=(10, 20), crs="EPSG:32630", transform=rasterio.Affine.identity()
    )
    b = SimpleNamespace(
        shape=(10, 20), crs="EPSG:32630", transform=rasterio.Affine.translation(1, 0)
    )
    with pytest.raises(ValueError, match="Unaligned"):
        assert_grid(a, b)
    with pytest.raises(ValueError, match="Weather"):
        weather({"daily": {"time": ["2099-02-01"]}}, datetime(2020, 1, 1))


def test_t17_expected_metrics():
    v = summary(np.array([0, 1, 0, 1]), np.array([0.0, 0.2, 0.5, 0.9]), 0.5)
    assert v["tp"] == 1 and v["fp"] == 1 and v["tn"] == 1 and v["fn"] == 1
    assert v["f1"] == 0.5 and v["iou"] == pytest.approx(1 / 3)
    assert v["brier"] == pytest.approx(0.225)


@pytest.mark.skipif(
    not (OUT / "latest.json").is_file(),
    reason="Run train-smoke or train before real-data integration",
)
def test_t06_t07_t17_dataset_to_export():
    torch.set_num_threads(2)
    run = load(OUT / "latest.json")
    assert run["status"] == "ok" and run["hazard"] == "flood"
    assert [m["name"] for m in run["results"]] == METHODS
    cfg = run["config"]
    split_check([load(DATA / k / "scene.json") for k in cfg["keys"]])
    s = scene(load(DATA / SMALL[-1] / "scene.json"), cfg["step"])
    for file, checksum in run["artifacts"].items():
        assert sha(OUT / file) == checksum
    with (
        rasterio.open(OUT / "prediction.tif") as p,
        rasterio.open(OUT / "truth.tif") as truth,
        rasterio.open(OUT / "uncertainty.tif") as unc,
    ):
        for src in [p, truth, unc]:
            assert (
                src.transform == s.transform
                and src.crs.to_string() == s.info["crs"]
                and src.nodata == 255
            )
            assert src.shape == s.mask.shape
            expected = rasterio.warp.transform_bounds(src.crs, "EPSG:4326", *src.bounds)
            assert s.info["output_bounds"] == pytest.approx(expected, abs=1e-9)
            assert np.array_equal(src.read(1) == 255, s.mask == 255)
        assert np.array_equal(truth.read(1), s.mask)
        assert {0, 1, 254, 255}.issubset(np.unique(s.mask))
        predicted = p.read(1)
    zpath = DATA.parent / "runs" / cfg["mode"] / "Masked fusion.pt"
    assert sha(zpath) == cfg["weights"]["Masked fusion"]["sha256"]
    model = network("Masked fusion")
    model.load_state_dict(
        torch.load(zpath, map_location="cpu", weights_only=True)["weights"]
    )
    z, _ = predict(s, "Masked fusion", model.eval())
    r = run["results"][-1]
    c = r["calibration"]
    from scipy.special import expit

    q = expit(c["slope"] * z + c["bias"])
    mask = s.mask < 2
    recheck = summary(s.mask[mask], q[mask], c["cut"])
    for metric in ("f1", "precision", "recall", "iou", "brier", "ece"):
        assert recheck[metric] == pytest.approx(r[metric])
    assert np.array_equal(predicted == 2, mask & (np.abs(q - c["cut"]) < 0.05))
    cases = {item["name"]: item for item in run["robustness"]}
    assert (
        cases["No satellite"]["coverage"]
        == cases["Conflicting spectra"]["coverage"]
        == 0
    )
    assert cases["No terrain"]["coverage"] > 0
    assert "Stale rainfall" in cases and "No weighting" in cases
    from ml.exposure import intersect

    observed, source = intersect(s, OUT)
    assert observed == run["exposure"]
    assert source["sha256"] == run["asset_source"]["sha256"]
    for counts in observed.values():
        assert (
            counts["mapped"]
            >= counts["overlap"] + counts["invalid"] + counts["unscored"]
        )
    encoded = json.dumps(run)
    for key in [
        "citizen",
        "user_id",
        "report_id",
        "email",
        "password",
        "secret.key",
        "token=",
    ]:
        assert key not in encoded
