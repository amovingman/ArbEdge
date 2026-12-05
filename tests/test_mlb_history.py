import hashlib
import json
from collections import Counter
from decimal import Decimal

import pandas as pd
import pytest

from app import mlb_history

NOW = pd.Timestamp("2026-07-01T12:00:00Z")
SETTINGS = {"entry_window_seconds": 120, "freshness_seconds": 120, "replay_step_seconds": 60,
            "settlement_grace_seconds": 300}
GAME = {"home": "Home", "away": "Away", "scheduled_at": (NOW + pd.Timedelta(minutes=2)).isoformat(),
        "first_pitch": (NOW + pd.Timedelta(minutes=2)).isoformat(),
        "settled_at": (NOW + pd.Timedelta(hours=3)).isoformat(), "home_score": 3, "away_score": 2}


def ticks(*, kind="moneyline", line=None):
    return pd.DataFrame([
        {"game_id": "source-one", "start_time": NOW + pd.Timedelta(minutes=2),
         "home_team": "Home", "away_team": "Away", "market": kind, "line": line,
         "side": side, "book": book, "ts": NOW - pd.Timedelta(seconds=1), "odds": 2.1,
         "is_suspended": False, "is_deleted": False, "is_alt": False, "max_bet_size": None}
        for book in ("pinnacle", "draftkings")
        for side in (("home", "away") if kind == "moneyline" else ("over", "under"))
    ])


def replay(data):
    diagnostics = Counter()
    return list(mlb_history.event_packets(data, "mlb-1", GAME, SETTINGS, diagnostics)), diagnostics


def test_replay_is_causal_and_keeps_original_quote_clocks():
    data = ticks()
    row = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=30), "odds": 2.5}
    packets, _ = replay(pd.concat([data, pd.DataFrame([row])], ignore_index=True))
    assert len(packets) == 2
    assert {q.decimal_odds for q in packets[0].quotes} == {Decimal("2.1")}
    first = next(q for q in packets[0].quotes if q.sportsbook_id == "pinnacle" and q.outcome_id == "home")
    later = next(q for q in packets[1].quotes if q.sportsbook_id == "pinnacle" and q.outcome_id == "home")
    assert first.source_price == "2.1" and later.source_price == "2.5"
    assert first.quoted_at == (NOW - pd.Timedelta(seconds=1)).to_pydatetime()
    assert later.observed_at == row["ts"].to_pydatetime()
    assert all(q.observed_at <= s.captured_at for s in packets for q in s.quotes)


@pytest.mark.parametrize("flag", ["is_suspended", "is_deleted", "is_alt"])
def test_unavailable_update_removes_the_previous_price(flag):
    data = ticks()
    row = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=30), flag: True}
    packets, _ = replay(pd.concat([data, pd.DataFrame([row])], ignore_index=True))
    assert len(packets) == 1  # Only one complete book remains after withdrawal.


def test_reinstatement_requires_a_new_source_update():
    data = ticks()
    deleted = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=30), "is_deleted": True}
    replacement = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=45), "odds": 2.4}
    packets, _ = replay(pd.concat([data, pd.DataFrame([deleted, replacement])], ignore_index=True))
    assert len(packets) == 2 and any(q.source_price == "2.4" for q in packets[-1].quotes)


def test_total_line_move_cannot_leave_the_old_board_available():
    data = ticks(kind="total runs", line=4.5)
    changed = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=30), "line": 5.5}
    packets, _ = replay(pd.concat([data, pd.DataFrame([changed])], ignore_index=True))
    assert len(packets) == 1


def test_unrelated_alternates_do_not_remove_the_main_line():
    data = ticks(kind="total runs", line=4.5)
    alternate = {**data.iloc[0].to_dict(), "ts": NOW + pd.Timedelta(seconds=30), "line": 6.5, "is_alt": True}
    packets, _ = replay(pd.concat([data, pd.DataFrame([alternate])], ignore_index=True))
    assert len(packets) == 2
    assert all(str(q.market.line) == "4.5" for q in packets[-1].quotes)


def test_equal_time_old_line_deletion_and_new_line_are_order_independent():
    data = ticks(kind="total runs", line=4.5)
    replacements = [{**row, "ts": NOW + pd.Timedelta(seconds=30), "line": 5.5}
                    for row in data.to_dict("records")]
    removals = [{**row, "ts": NOW + pd.Timedelta(seconds=30), "is_deleted": True}
                for row in data.to_dict("records")]
    source = pd.concat([data, pd.DataFrame(removals + replacements)], ignore_index=True)
    a, _ = replay(source)
    b, _ = replay(source.sample(frac=1, random_state=10))
    assert len(a) == len(b) == 2
    assert a[-1].model_dump_json() == b[-1].model_dump_json()
    assert all(str(q.market.line) == "5.5" for q in a[-1].quotes)


def test_conflicting_equal_time_prices_are_unavailable_in_any_order():
    data = ticks()
    contradiction = {**data.iloc[0].to_dict(), "odds": 3.0}
    for source in (pd.concat([data, pd.DataFrame([contradiction])], ignore_index=True),
                   pd.concat([pd.DataFrame([contradiction]), data], ignore_index=True)):
        packets, diagnostics = replay(source)
        assert packets == [] and diagnostics["conflicting_equal_time_keys"] == 1


def test_carried_prices_expire_and_do_not_receive_replay_timestamps():
    data = ticks()
    data["ts"] = NOW - pd.Timedelta(seconds=120)
    packets, _ = replay(data)
    assert len(packets) == 1
    assert all(q.quoted_at == (NOW - pd.Timedelta(seconds=120)).to_pydatetime() for q in packets[0].quotes)


def test_event_matching_rejects_alias_duplicates_and_ambiguous_doubleheaders():
    metadata = ticks()[["game_id", "home_team", "away_team", "start_time"]].drop_duplicates()
    assert mlb_history.match_events(metadata, {"mlb-1": GAME})[0] == {"source-one": "mlb-1"}
    alias = metadata.assign(game_id="source-alias")
    mapping, report = mlb_history.match_events(pd.concat([metadata, alias]), {"mlb-1": GAME})
    assert not mapping and report["duplicate_provider_id_for_official_game"] == 2
    assert not mlb_history.match_events(metadata, {"mlb-1": GAME, "mlb-2": GAME})[0]


def official_payload():
    return {"dates": [{"games": [{
        "gamePk": 1, "gameType": "R", "gameDate": GAME["scheduled_at"],
        "status": {"abstractGameState": "Final"},
        "gameInfo": {"firstPitch": GAME["first_pitch"], "gameDurationMinutes": 120, "delayDurationMinutes": 10},
        "teams": {"home": {"team": {"name": "Home"}, "score": 3},
                  "away": {"team": {"name": "Away"}, "score": 2}},
    }]}]}


def test_official_scores_and_game_timing_are_validated(tmp_path):
    path = tmp_path / "schedule.json"
    payload = official_payload()
    path.write_text(json.dumps(payload))
    records, _ = mlb_history.official_games(path, 300)
    assert pd.Timestamp(records["mlb-1"]["settled_at"]) == pd.Timestamp(GAME["first_pitch"]) + pd.Timedelta(minutes=135)
    payload["dates"][0]["games"][0]["gameInfo"].pop("firstPitch")
    path.write_text(json.dumps(payload))
    assert mlb_history.official_games(path, 300)[0] == {}


def test_preparation_cache_and_official_identity_are_hash_checked(tmp_path, monkeypatch):
    raw, cache = tmp_path / "raw", tmp_path / "cache"
    raw.mkdir()
    ticks().to_parquet(raw / "2026-07-01.parquet", index=False)
    (raw / "mlb-schedule.json").write_text(json.dumps(official_payload()))
    info = {"files": [{"name": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in raw.iterdir()]}
    (tmp_path / "selection-protocol.json").write_text(json.dumps(SETTINGS))
    monkeypatch.setattr(mlb_history, "ROOT", tmp_path)
    monkeypatch.setattr(mlb_history, "source_manifest", lambda: info)
    value = mlb_history.prepare(raw, cache)
    assert value["matched_regular_games"] == 1
    assert len(list(mlb_history.replay(cache, mlb_history.load_preparation(cache)))) == 2
    (cache / "2026-07-01.parquet").write_bytes(b"modified")
    with pytest.raises(ValueError, match="hash mismatch"):
        mlb_history.load_preparation(cache)
