from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.detection import scan
from app.feed import DEFAULT_CONFIG, source_metadata
from app.ingestion import CurrentOdds
from app.reference import enumerate_arbitrage
from app.service import OpportunityService
from app.sources import LiveConfig
from tests.test_sources import NOW, source_for


def test_default_feed_selects_actual_bookmaker_ids_and_requires_a_key(monkeypatch):
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    monkeypatch.delenv("ARBEDGE_FEED_MODE", raising=False)
    monkeypatch.delenv("ARBEDGE_LIVE_CONFIG", raising=False)
    config = LiveConfig.model_validate_json(DEFAULT_CONFIG.read_text())
    assert config.sport_key == "basketball_nba"
    assert set(config.books) == {"draftkings", "fanduel", "betmgm", "betrivers"}
    metadata = source_metadata()
    assert metadata["mode"] == "live" and metadata["configured"] is False
    service = OpportunityService(SimpleNamespace(expire=lambda *a, **k: None), None,
                                 runtime_metadata=metadata)
    view = service.current()
    assert not view["opportunities"] and view["quote_count"] == view["book_count"] == 0
    assert "ODDS_API_KEY" in view["source"]["setup_message"]
    assert {b["name"] for b in view["source"]["configured_books"]} == {
        "DraftKings", "FanDuel", "BetMGM", "BetRivers",
    }
    monkeypatch.setenv("ODDS_API_KEY", "test-value-not-for-output")
    assert source_metadata()["configured"] is True
    assert "test-value-not-for-output" not in str(source_metadata())


def test_provider_metadata_survives_checkpoint_and_removes_started_events(provider_payload, live_config):
    provider_payload[0]["bookmakers"][0]["title"] = "Provider Book Title"
    snapshot = source_for(provider_payload, live_config).fetch()
    event = snapshot.events["synthetic-event"]
    assert (event.home_team, event.away_team) == ("Home Club", "Away Club")
    assert snapshot.book_names == {"book-a": "Provider Book Title"}
    state = CurrentOdds(max_age=timedelta(hours=2))
    state.ingest(snapshot, at=NOW)
    restored = CurrentOdds.restore(state.checkpoint())
    assert restored.snapshot(at=NOW).events == snapshot.events
    assert restored.snapshot(at=NOW).book_names == snapshot.book_names
    assert scan(snapshot, at=NOW)
    assert restored.snapshot(at=event.commence_time).quotes == ()
    assert scan(snapshot, at=event.commence_time, max_age=timedelta(hours=2)) == ()
    assert enumerate_arbitrage(snapshot, replay_at=event.commence_time,
                               max_age=timedelta(hours=2)) == ()


def test_metadata_participates_in_snapshot_idempotency(provider_payload, live_config):
    snapshot = source_for(provider_payload, live_config).fetch()
    state = CurrentOdds()
    state.ingest(snapshot, at=NOW)
    with pytest.raises(ValueError, match="reused"):
        state.ingest(snapshot.model_copy(update={"book_names": {"book-a": "Different"}}), at=NOW)


def test_worker_without_a_key_does_not_connect_or_publish(monkeypatch, capsys):
    from app import worker

    monkeypatch.setattr("sys.argv", ["worker", "--mode", "live"])
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    monkeypatch.setattr(worker.PostgresStore, "initialize", lambda _: pytest.fail("Unexpected DB write"))
    def stop(_):
        raise InterruptedError("test stop")
    monkeypatch.setattr(worker.time, "sleep", stop)
    with pytest.raises(InterruptedError):
        worker.main()
    assert "Waiting for ODDS_API_KEY" in capsys.readouterr().out


def test_worker_latches_exhausted_quota_without_more_requests(monkeypatch, provider_payload, live_config):
    from app import worker

    snapshot = source_for(provider_payload, live_config).fetch()
    monkeypatch.setattr("sys.argv", ["worker", "--mode", "live"])
    monkeypatch.setenv("ODDS_API_KEY", "test-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    calls = []
    provider = SimpleNamespace(quota={"x-requests-remaining": "0"})
    monkeypatch.setattr(worker, "OddsAPISource", lambda *a, **k: provider)
    def poll(*args):
        calls.append("poll")
        return snapshot
    monkeypatch.setattr(worker, "poll_once", poll)
    monkeypatch.setattr(worker, "PostgresStore", lambda _: SimpleNamespace(
        initialize=lambda: None, read=lambda _: None,
        publish=lambda *a, **k: SimpleNamespace(sequence=1, cursor=0),
    ))
    monkeypatch.setattr(worker, "OpportunityService", lambda *a, **k: SimpleNamespace(current=lambda: None))
    sleeps = []
    def stop(_):
        sleeps.append(1)
        if len(sleeps) == 2:
            raise InterruptedError("test stop")
    monkeypatch.setattr(worker.time, "sleep", stop)
    with pytest.raises(InterruptedError):
        worker.main()
    assert calls == ["poll"]
