import hashlib
import io

import pandas as pd
import pytest

from app import history_data


def board(*, book="draftkings", market="ml", sport="basketball_nba", line=None,
          sides=("home", "away"), game="example"):
    return [{
        "snapshot_ts": "2026-10-19T12:00:00Z", "commence_time": "2026-10-19T13:00:00Z",
        "game_id": game, "home": "Home", "away": "Away", "sport": sport,
        "market": market, "side": side, "line": line, "book": book, "american_odds": 110,
    } for side in sides]


def test_count_complete_cross_book_snapshots_without_counting_quote_rows():
    raw = pd.DataFrame(board() + board(book="fanduel") + board(book="kalshi"))
    prices, selection = history_data.prepare_prices(raw)
    assert selection["raw_quote_rows"] == 6
    assert len(prices) == 4
    assert len(prices.groupby(history_data.FRAME, dropna=False)) == 1
    assert len(prices.groupby(history_data.BOARD, dropna=False)) == 2
    assert set(prices.book) == {"draftkings", "fanduel"}


@pytest.mark.parametrize("market,line,sport,sides,accepted", [
    ("total", 2.5, "soccer_epl", ("over", "under"), True),
    ("total", 2.25, "soccer_epl", ("over", "under"), False),
    ("total", 2, "soccer_epl", ("over", "under"), False),
    ("ml", None, "soccer_epl", ("home", "away"), False),
    ("ml", None, "soccer_epl", ("home", "away", "draw"), True),
    ("ml", None, "unknown", ("home", "away"), False),
])
def test_settlement_shapes_and_ambiguous_lines_fail_closed(market, line, sport, sides, accepted):
    args = {"market": market, "line": line, "sport": sport, "sides": sides}
    prices, _ = history_data.prepare_prices(pd.DataFrame(board(**args) + board(book="fanduel", **args)))
    assert bool(len(prices)) is accepted


def test_duplicate_observations_are_not_additional_snapshots():
    with pytest.raises(ValueError, match="Duplicate"):
        history_data.prepare_prices(pd.DataFrame(board() + board()))


def test_schedule_revisions_do_not_replace_original_capture_times():
    original = board() + board(book="fanduel")
    revised = [{**row, "snapshot_ts": "2026-10-19T12:05:00Z",
                "commence_time": "2026-10-19T13:05:00Z"} for row in original]
    prices, report = history_data.prepare_prices(pd.DataFrame(original + revised))
    assert report["events_with_schedule_revisions"] == 1
    assert prices.snapshot_ts.nunique() == 2
    assert prices.commence_time.nunique() == 2
    assert len(prices.groupby(history_data.FRAME, dropna=False)) == 2


def test_started_incomplete_and_ambiguous_event_observations_are_excluded():
    rows = board() + board(book="fanduel")
    rows[0]["snapshot_ts"] = "2026-10-19T13:00:00Z"
    assert history_data.prepare_prices(pd.DataFrame(rows))[0].empty
    rows = board() + board(book="fanduel")
    rows[-1]["home"] = "Different Home"
    data, report = history_data.prepare_prices(pd.DataFrame(rows))
    assert data.empty and report["ambiguous_event_ids"] == ["example"]


def test_pinned_fetch_is_idempotent_and_rejects_modified_files(tmp_path, monkeypatch):
    payload = b"original historical file"
    info = {"files": [{"name": "example", "bytes": len(payload),
                       "sha256": hashlib.sha256(payload).hexdigest(), "url": "https://example.invalid"}]}
    monkeypatch.setattr(history_data, "manifest", lambda: info)
    calls = []
    def download(*args, **kwargs):
        calls.append(1)
        return io.BytesIO(payload)
    monkeypatch.setattr(history_data, "urlopen", download)
    history_data.fetch(tmp_path)
    history_data.fetch(tmp_path)
    assert calls == [1]
    (tmp_path / "example").write_bytes(b"modified")
    with pytest.raises(ValueError, match="wrong hash"):
        history_data.fetch(tmp_path)


def test_fetch_rejects_size_overruns_and_never_keeps_partial_data(tmp_path, monkeypatch):
    monkeypatch.setattr(history_data, "manifest", lambda: {"files": [
        {"name": "example", "bytes": 1, "sha256": "unused", "url": "https://example.invalid"},
    ]})
    monkeypatch.setattr(history_data, "urlopen", lambda *a, **k: io.BytesIO(b"too large"))
    with pytest.raises(ValueError, match="exceeded"):
        history_data.fetch(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_results_require_mirrored_scores_and_identities(tmp_path):
    rows = [
        {"game_id": "example", "venue": "home", "team": "Home", "opponent": "Away",
         "team_score": 3, "opp_score": 2, "commence_time": "2026-10-19T13:00:00Z"},
        {"game_id": "example", "venue": "away", "team": "Away", "opponent": "Home",
         "team_score": 2, "opp_score": 3, "commence_time": "2026-10-19T13:00:00Z"},
    ]
    path = tmp_path / "team_results.parquet"
    pd.DataFrame(rows).to_parquet(path)
    assert history_data.read_results(tmp_path)["example"]["home_score"] == 3
    rows[1]["opp_score"] = 4
    pd.DataFrame(rows).to_parquet(path)
    assert history_data.read_results(tmp_path) == {}
