import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.archive import HistoricalService
from app.backtest import DATA
from app.main import create_app


@pytest.fixture(scope="module")
def archive():
    return HistoricalService()


def test_archive_reproduces_frozen_scan_counts_without_future_or_stale_prices(archive):
    expected = json.loads(Path("tests/fixtures/archive-expected.json").read_text())
    detections = 0
    original = {q.model_dump_json() for q in archive.quotes}
    for i, scan in enumerate(expected["scans"]):
        view = archive.current(i)
        at = datetime.fromisoformat(view["source"]["logical_time"])
        assert at == datetime.fromisoformat(scan["at"])
        assert view["quote_count"] == scan["fresh_quotes"]
        assert len(view["opportunities"]) == scan["raw_detections"]
        for quote in archive._snapshot(i).quotes:
            assert quote.model_dump_json() in original
            assert quote.observed_at <= at < archive.events[quote.market.event_id].commence_time
            assert 0 <= (at - quote.quoted_at).total_seconds() <= 120
        detections += len(view["opportunities"])
    assert detections == 104
    assert archive.current(0)["quotes"]["quotes"] == []
    assert archive.current(len(archive.times) - 1)["opportunities"] == []


def test_paused_archive_keeps_dates_and_independent_seeks_and_real_names(archive):
    view = archive.current()
    assert view["source"]["mode"] == "historical"
    assert view["source"]["clock_running"] is False
    assert view["source"]["logical_time"].startswith("2026-07-13")
    assert view["archive"]["dataset_books"] == 11
    assert view["book_count"] == 9
    assert view["quote_count"] == 48
    assert view["opportunities"][0]["event_name"] in {"England vs Argentina", "France vs Spain"}
    assert "FanDuel" in view["quotes"]["book_names"].values()
    assert all(Decimal(item["preview"]["worst_profit"]) > 0 for item in view["opportunities"]
               if item["preview"]["status"] == "actionable")
    assert any("0.001" in str(item["preview"]) for item in view["opportunities"])
    view["opportunities"].clear()
    archive.current(0)
    assert archive.current()["opportunities"]  # No shared mutable selection/cache.


def test_archive_api_health_seeking_validation_and_history_without_services(archive):
    with TestClient(create_app(archive)) as client:
        assert client.get("/api/health").json()["storage"] == "local_archive"
        assert client.get("/api/opportunities?step=0").json()["quote_count"] == 0
        assert client.get("/api/opportunities").json()["quote_count"] == 48
        for value in (-1, 13, "invalid"):
            assert client.get(f"/api/opportunities?step={value}").status_code == 422
        page = client.get("/api/history?limit=2").json()
        assert len(page["entries"]) == 2
        older = client.get(f"/api/history?before={page['next_before']}").json()
        assert all(row["sequence"] < page["next_before"] for row in older["entries"])


def test_historical_default_startup_needs_no_database_or_key(monkeypatch):
    monkeypatch.setenv("ARBEDGE_FEED_MODE", "historical")
    monkeypatch.setenv("DATABASE_URL", "postgresql://unreachable")
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    with TestClient(create_app()) as client:
        assert client.get("/api/opportunities").json()["source"]["mode"] == "historical"


def test_modified_archive_is_rejected(tmp_path):
    (tmp_path / "provenance.json").write_text((DATA.parent / "provenance.json").read_text())
    csv = tmp_path / DATA.name
    csv.write_text("changed")
    with pytest.raises(ValueError, match="hash"):
        HistoricalService(csv)
