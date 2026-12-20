"""Local tests for the paired change study. Run with the damage environment."""

import numpy as np
import pytest
import rasterio
from scipy.ndimage import gaussian_filter, shift

from ml.acquire import load
from ml.damage.acquire import path_for
from ml.damage.run import OUT, SIZE, geometry, measure, metrics, register


def test_known_registration_displacement():
    rng = np.random.default_rng(22)
    base = gaussian_filter(rng.normal(size=(160, 160)), 1).astype("float32")
    pre = np.stack([base] * 3)
    post = shift(pre, (0, 5, -7), order=0)
    corrected, mask, q = register(pre, post, np.ones((160, 160), dtype=bool))
    assert (q["dx"], q["dy"]) == (7, -5)
    assert q["correlation_after"] > q["correlation_before"]
    assert not mask[0, 0]
    assert np.allclose(pre[:, mask], corrected[:, mask])


def test_abstention_for_blank_data_and_invalid_paths():
    raw = np.zeros((3, 96, 96), dtype=np.float32)
    valid = np.ones((96, 96), dtype=bool)
    _, _, quality = register(raw, raw, valid)
    assert quality["weak"]
    score, mask = measure(raw, raw, valid)
    assert not mask[0, 0] and not score.any()
    with pytest.raises(ValueError):
        path_for("annotations", "../../private.geojson")
    with pytest.raises(ValueError):
        geometry("LINESTRING (20 3, 2000 1)", "Road")


def test_metric_excludes_missing_candidates():
    rows = [
        {"object": "Road", "candidate": p, "reference": r}
        for p, r in [(True, True), (False, True), (True, False), (None, True)]
    ]
    m = metrics(rows, "Road")
    assert m["total"] == 4 and m["evaluated"] == 3 and m["f1"] == 0.5


def test_local_geotiff_and_side_by_side_layers():
    if not (OUT / "summary.json").exists():
        pytest.skip("Run python -m ml.damage.run to verify paired imagery")
    summary = load(OUT / "summary.json")
    assert summary["hazard"] == "flood" and load(OUT / "state.json")["status"] == "ok"
    assert len(summary["scenes"]) == len(summary["files"])
    for scene in summary["scenes"]:
        index = scene["index"]
        with rasterio.open(OUT / f"{index}-change.tif") as ds:
            assert ds.crs.to_epsg() == 4326
            assert list(ds.bounds) == pytest.approx(scene["bounds"])
            assert ds.width == ds.height == SIZE
            assert ds.nodata == 255 and set(np.unique(ds.read(1))) <= {0, 1, 255}
        for layer in ("before", "after", "impact", "reference", "change"):
            assert (OUT / f"{index}-{layer}.webp").stat().st_size > 100
