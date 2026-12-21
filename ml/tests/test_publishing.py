import pytest

from ml.acquire import load,save,sha
from ml.publishing import publication


def test_publication_hides_interrupted_attempts_and_does_not_expose_errors(tmp_path):
    target=tmp_path/"impacts.json"
    marker=tmp_path/"impacts.state.json"
    save(target,{"status":"old"})
    with pytest.raises(ValueError):
        with publication(target):
            assert load(marker)["status"]=="processing"
            raise ValueError("arbitrary local path")
    assert load(target)=={"status":"old"}
    assert load(marker)["status"]=="failed"
    assert "arbitrary local path" not in marker.read_text()
    with publication(target):
        save(target,{"status":"ok"})
    assert load(marker)["status"]=="ok"
    assert load(marker)["sha256"]==sha(target)
