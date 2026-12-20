from datetime import date

import pytest

from ml.acquire import OUT, load
from ml.impacts import features, label, prepare, split


def test_conditional_and_separated():
    assert label("0") is None and label("") is None and label("NA") is None
    assert label("4") == 0 and label("5") == 1
    a, b = date(2016, 1, 2), date(2016, 2, 1)
    assert split("27", a, b) == "test" and split("18", a, b) is None
    assert split("27", date(2014, 1, 1), b) is None
    assert split("27,8", a, b) is None
    row = {
        "UEI": "one",
        "District_LGD_Codes": "31,31,32,None",
        "Main Cause": "heavy rain",
        "Human fatality": "5",
    }
    x = features(row, a, b)
    assert x[:2] == [2, 31]
    assert x == features({**row, "Human fatality": "1"}, a, b)
    with pytest.raises(ValueError, match="repeated"):
        prepare([{**row, "Human fatality": ""}] * 2)


def test_aggregate_impact_coverage():
    path = OUT / "impacts.json"
    if not path.exists():
        pytest.skip("Run impacts first")
    record = load(path)
    assert (
        sum(v["n"] for v in record["splits"].values()) + sum(record["omitted"].values())
        == record["rows"]
    )
    assert record["hazard"] == "flood" and record["threshold_count"] == 5
    assert 0 <= record["test"]["brier"] <= 1
    assert "series" not in record and "UEI" not in str(record)
