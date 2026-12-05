import gzip
import json
from datetime import timedelta

import pytest

from app import mlb_cache
from app.schemas import EventInfo
from tests.test_roi import NOW, packet


@pytest.fixture
def context(tmp_path, monkeypatch):
    config = {"replay_step_seconds": 60, "freshness_seconds": 120}
    (tmp_path / "selection-protocol.json").write_text(json.dumps(config))
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "preparation.json").write_text("{}")
    preparation = {"matched_regular_games": 1, "counts": {}, "matching_exclusions": {},
                   "result_exclusions": {}, "preparation_source_sha256": "test-source"}
    monkeypatch.setattr(mlb_cache, "ROOT", tmp_path)
    monkeypatch.setattr(mlb_cache, "protocol", lambda: config)
    monkeypatch.setattr(mlb_cache, "load_preparation", lambda _: preparation)
    return cache, cache / "opportunities.jsonl.gz"


def snapshot(at=NOW, price="2.10"):
    value = packet(at=at, price=price)
    return value.model_copy(update={
        "events": {"example": EventInfo(home_team="Home", away_team="Away", commence_time=NOW + timedelta(hours=1))},
        "quotes": tuple(q.model_copy(update={"quoted_at": at - timedelta(seconds=90),
                                              "observed_at": at - timedelta(seconds=90)}) for q in value.quotes),
    })


def test_cache_uses_protocol_freshness_and_sorts_without_exposing_scores(context, monkeypatch):
    cache, path = context
    frames = [snapshot(NOW + timedelta(minutes=1)), snapshot()]
    monkeypatch.setattr(mlb_cache, "replay", lambda *a, **k: iter(frames))
    metadata = mlb_cache.build(cache, path)
    assert metadata["counts"]["candidate_event_frames"] == 2
    values = list(mlb_cache.records(path))
    assert [row["at"] for row in values] == sorted(row["at"] for row in values)
    assert "home_score" not in gzip.decompress(path.read_bytes()).decode()
    assert values[0]["candidates"][0]["legs"][0]["observed_at"] != values[0]["at"]


def test_duplicate_event_frames_do_not_inflate_counts(context, monkeypatch):
    cache, path = context
    frame = snapshot()
    monkeypatch.setattr(mlb_cache, "replay", lambda *a, **k: iter([frame, frame]))
    value = mlb_cache.build(cache, path)
    assert value["counts"]["unique_event_frames"] == 1
    assert value["counts"]["duplicate_replay_frames"] == 1


def test_conflicting_event_frame_content_is_rejected(context, monkeypatch):
    cache, path = context
    monkeypatch.setattr(mlb_cache, "replay", lambda *a, **k: iter([snapshot(), snapshot(price="2.20")]))
    with pytest.raises(ValueError, match="Conflicting"):
        mlb_cache.build(cache, path)
    assert not (cache / "candidate-sort.sqlite").exists()


def test_modified_opportunity_cache_is_rejected(context, monkeypatch):
    cache, path = context
    monkeypatch.setattr(mlb_cache, "replay", lambda *a, **k: iter([snapshot()]))
    mlb_cache.build(cache, path)
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        list(mlb_cache.records(path))
