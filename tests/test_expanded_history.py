import gzip
import json
from datetime import timedelta

import pytest

from app import expanded_history
from app.expanded_experiment import evaluate
from app.expanded_history import cache_candidates, settings
from tests.test_entry_selection import record
from tests.test_mlb_cache import snapshot
from tests.test_roi import NOW, config, packet, result


def test_expanded_cache_keeps_original_clocks_and_sorts_positive_frames(tmp_path, monkeypatch):
    monkeypatch.setattr(expanded_history, "ROOT", tmp_path)
    path = tmp_path / "candidates.json.gz"
    first, later = snapshot(), snapshot(NOW + timedelta(minutes=1))
    audit = cache_candidates(iter([later, first, first]), path, settings())
    assert audit["counts"]["candidate_frames"] == 2
    assert audit["counts"]["duplicate_frames"] == 1
    with gzip.open(path, "rt") as stream:
        records = json.load(stream)
    assert [row["at"] for row in records] == [first.captured_at.isoformat(), later.captured_at.isoformat()]
    assert records[0]["candidates"][0]["legs"][0]["quoted_at"] != records[0]["at"]
    assert all("score" not in key for row in records for key in row)
    with pytest.raises(ValueError, match="Conflicting"):
        cache_candidates(iter([first, snapshot(price="2.20")]), path, settings())


def test_expanded_comparison_reports_all_seeds_and_legacy_neutral_controls():
    source = packet()
    bundle = {"records": [record(source)], "settlements": {"example": result().model_dump(mode="json")}, "audit": {}}
    plan = {**settings(), "seeds": [101, 401], "original_seeds": [401], "bootstrap_repetitions": 20}
    output = evaluate(bundle, config(), plan)
    for policy in output["policies"].values():
        assert [run["seed"] for run in policy["runs"]] == [101, 401]
        assert policy["summary"]["seed_count"] == 2
        assert policy["original_five_seeds"]["seed_count"] == 1
    assert output["policies"]["legacy_kelly"] == output["policies"]["refined_kelly"]
    assert output["uncertainty"]["roi_difference_percentage_points_95_interval"] == [0, 0]
