import shutil

import pytest
import rasterio

from ml.acquire import load, save, sha
from ml.damage.acquire import DATA
from ml.damage.local_pair import process


def test_reject_invalid_or_undocumented_pair(tmp_path):
    with pytest.raises(ValueError, match="scene name"):
        process("../other", tmp_path, tmp_path)
    save(tmp_path / "unlicensed" / "manifest.json", {"source": "test"})
    with pytest.raises(ValueError, match="rights"):
        process("unlicensed", tmp_path, tmp_path)


def test_permitted_pair_stays_private(tmp_path):
    if not (DATA / "acquisition.json").exists():
        pytest.skip("Acquire the permitted Germany pairs first")
    source = load(DATA / "acquisition.json")[0]
    target = tmp_path / "study"
    target.mkdir()
    meta = {
        "source": "SpaceNet 8 Germany training",
        "event": "2021-07-14",
        "license": source["PRE-event"]["license"],
        "permitted_local_analysis": True,
    }
    for stage in ("pre", "post"):
        kind = stage.upper() + "-event"
        record = source[kind]
        shutil.copyfile(
            DATA / kind / record["source"].split("/")[-1], target / (stage + ".tif")
        )
        meta[stage] = {
            "sha256": record["sha256"],
            "timing_reference": "SpaceNet catalogue mapping " + kind,
        }
    manifest = target / "manifest.json"
    save(manifest, meta)
    store = tmp_path / "local-output"
    result = process("study", tmp_path, store)
    tif = store / "study" / "difference.tif"
    assert result["output_sha256"] == sha(tif)
    with rasterio.open(tif) as src:
        assert src.read(1, masked=True).count() == result["valid_pixels"] > 0
        assert src.crs.to_epsg() == 4326
    meta["post"]["sha256"] = "0" * 64
    save(manifest, meta)
    with pytest.raises(ValueError, match="digest"):
        process("study", tmp_path, store)
