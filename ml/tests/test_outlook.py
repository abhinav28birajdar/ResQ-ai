import numpy as np
import pytest

from ml.outlook.run import ROOT, WINDOW, dataset, features


def test_lag_inputs_ignore_target_and_future():
    q = np.arange(12, dtype=float)
    rain = np.ones(12)
    original = features(q, rain, 8, 4, 220, 10, 20, 70)
    q[8:] = 1e8
    rain[8:] = 1e8
    assert original == features(q, rain, 8, 4, 220, 10, 20, 70)
    assert original[0] == 7 / 4 and original[4] == 7


@pytest.mark.skipif(
    not (ROOT / "Pune" / "sources.json").exists(),
    reason="Run the India outlook experiment first",
)
def test_unseen_area_and_time():
    data, sites = dataset()
    assert len({tuple(s["flow_point"]) for s in sites}) == len(sites)
    for role, (x, y, dates) in data.items():
        assert len(x) == len(y) == len(dates)
        assert set(y) == {0, 1}
        assert all(WINDOW[role][0] <= int(day[:4]) <= WINDOW[role][1] for day in dates)
    assert max(data["train"][2]) < min(data["validation"][2])
    assert max(data["validation"][2]) < min(data["test"][2])
