import json
from datetime import timedelta
from decimal import Decimal

import pytest

from app import mlb_experiment
from app.entry_selection import EntryControls
from app.mlb_experiment import (
    evaluate,
    paired_uncertainty,
    passes_validation,
    split_cohorts,
    verified_inputs,
)
from app.mlb_history import ROOT, protocol
from tests.test_entry_selection import record
from tests.test_roi import NOW, config, packet, result


def settings():
    return {**protocol(), "development_end": (NOW + timedelta(days=1)).isoformat(),
            "validation_end": (NOW + timedelta(days=2)).isoformat(), "bootstrap_repetitions": 100}


def plan():
    return json.loads((ROOT / "experiment-plan.json").read_text())


def test_cohorts_use_event_start_and_exclude_captures_across_cutoff():
    cfg = settings()
    boundary = NOW + timedelta(days=1)
    data = [record(packet("later", at=boundary - timedelta(minutes=1))), record(packet("later", at=boundary))]
    results = {"early": result("early"),
               "later": result("later", start=boundary, end=boundary + timedelta(hours=2))}
    cohorts = split_cohorts(data, results, cfg)
    assert set(cohorts["development"]["results"]) == {"early"}
    assert set(cohorts["validation"]["results"]) == {"later"}
    assert cohorts["validation"]["records"] == [data[1]]
    assert cohorts["validation"]["excluded_boundary_frames"] == 1
    with pytest.raises(ValueError, match="Unmatched"):
        split_cohorts(data, {}, cfg)


def test_bootstrap_pairs_seed_and_event_and_reports_zero_turnover():
    baseline = [{"seed": 1, "trades": [{"event_id": "one", "profit": "1", "cost": "10"}]}]
    alternative = [{"seed": 1, "trades": [{"event_id": "one", "profit": "2", "cost": "10"}]}]
    output = paired_uncertainty(baseline, alternative, ["one", "no-trade"], 100, 42)
    assert output["roi_difference_percentage_points_95_interval"] == [10, 10]
    assert 0 < output["undefined_replicates"] < 100
    assert output == paired_uncertainty(baseline, alternative, ["one", "no-trade"], 100, 42)
    empty = paired_uncertainty([{"seed": 1, "trades": []}], [{"seed": 1, "trades": []}], ["one"], 10, 42)
    assert empty["valid_replicates"] == 0 and empty["roi_difference_percentage_points_95_interval"] is None
    with pytest.raises(ValueError, match="paired"):
        paired_uncertainty(baseline, [{**alternative[0], "seed": 2}], ["one"], 10, 42)


def test_validation_rejects_high_roi_on_insufficient_trades_or_uncertainty():
    baseline = {"mean_roi_percent": "3", "minimum_trade_count": 30, "maximum_trade_count": 30}
    proposed = {"mean_roi_percent": "7", "minimum_trade_count": 20}
    interval = {"roi_difference_percentage_points_95_interval": [1, 6], "valid_replicates": 100}
    assert passes_validation({"promotable": True}, baseline, proposed, interval, settings(), plan()) == (True, [])
    for changed in ({**proposed, "minimum_trade_count": 19}, {**proposed, "mean_roi_percent": None}):
        assert not passes_validation({"promotable": True}, baseline, changed, interval, settings(), plan())[0]
    for changed in ({**interval, "roi_difference_percentage_points_95_interval": [-1, 6]},
                    {**interval, "valid_replicates": 94}):
        assert not passes_validation({"promotable": True}, baseline, proposed, changed, settings(), plan())[0]


def test_test_returns_cannot_change_selection_and_baseline_is_kept_for_small_sample():
    early = packet("early")
    validation = packet("validation", at=NOW + timedelta(days=1))
    test = packet("test", at=NOW + timedelta(days=2), price="2.50")
    results = {name: result(name, start=source.captured_at + timedelta(hours=1),
                            end=source.captured_at + timedelta(hours=3))
               for name, source in (("early", early), ("validation", validation), ("test", test))}
    data = [record(source) for source in (early, validation, test)]
    first = evaluate(data, results, config(), settings(), plan())
    second = evaluate(data[:2] + [record(packet("test", at=test.captured_at, price="2.10"))],
                      results, config(), settings(), plan())
    assert first["selection_lock"] == second["selection_lock"]
    assert first["selection_lock_sha256"] == second["selection_lock_sha256"]
    assert not first["selection_lock"]["promoted"]
    assert first["test"]["baseline_kelly"] == first["test"]["selected_kelly"]
    assert Decimal(first["test"]["roi_difference"]["percentage_points"]) == 0
    assert first["test"]["baseline_kelly"]["summary"] != second["test"]["baseline_kelly"]["summary"]
    assert first["selection_lock"]["controls"] == EntryControls().model_dump(mode="json")


def test_opportunity_cache_provenance_and_slot_are_verified_before_strategy(monkeypatch, tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "preparation.json").write_text("{}")
    opportunities = cache / "opportunities.jsonl.gz"
    metadata_path = opportunities.with_suffix(".meta.json")
    metadata = {"preparation_sha256": mlb_experiment.digest(cache / "preparation.json"),
                "protocol_sha256": mlb_experiment.digest(ROOT / "selection-protocol.json"),
                "replay_source_sha256": mlb_experiment.digest(mlb_experiment.Path(mlb_experiment.mlb_history.__file__)),
                "cache_builder_sha256": mlb_experiment.digest(mlb_experiment.Path(mlb_experiment.mlb_cache.__file__))}
    metadata_path.write_text(json.dumps(metadata))
    monkeypatch.setattr(mlb_experiment.mlb_history, "load_preparation", lambda path: {})
    source = record(packet())
    monkeypatch.setattr(mlb_experiment.mlb_cache, "records", lambda path: [source])
    assert verified_inputs(cache, opportunities)[0] == [source]
    source["slot"] += 1
    with pytest.raises(ValueError, match="slot"):
        verified_inputs(cache, opportunities)
    metadata_path.write_text(json.dumps({**metadata, "protocol_sha256": "changed"}))
    with pytest.raises(ValueError, match="provenance"):
        verified_inputs(cache, opportunities)


def test_validated_controls_are_locked_before_test_and_can_select_later_better_entry():
    cfg = {**settings(), "minimum_development_trades": 1}
    experiment_plan = {**plan(), "minimum_validation_trades": 1}
    data, results = [], {}
    for day, event in enumerate(("early", "validation", "test")):
        at = NOW + timedelta(days=day)
        data += [record(packet(event, at=at, price="2.04")),
                 record(packet(event, at=at + timedelta(minutes=1), price="2.10"))]
        results[event] = result(event, start=at + timedelta(hours=1), end=at + timedelta(hours=3))
    output = evaluate(data, results, config(), cfg, experiment_plan)
    assert output["selection_lock"]["promoted"]
    assert Decimal(output["selection_lock"]["controls"]["minimum_net_return"]) > 0
    assert Decimal(output["test"]["roi_difference"]["percentage_points"]) > 0
    assert output["test"]["uncertainty"]["roi_difference_percentage_points_95_interval"][0] > 0
