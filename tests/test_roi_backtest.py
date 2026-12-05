from datetime import timedelta
from decimal import Decimal

import pandas as pd

from app.history_data import prepare_prices
from app.roi_backtest import ResearchProtocol, evaluate, packets, paired_interval, qualify_scores
from tests.test_history_data import board
from tests.test_roi import NOW, config


def source_data():
    rows = board(game="early") + board(game="early", book="fanduel")
    for at in ("2026-10-19T12:00:00Z", "2026-10-24T12:00:00Z"):
        rows += [{**row, "snapshot_ts": at, "commence_time": "2026-10-24T13:00:00Z"}
                 for row in board(game="later") + board(game="later", book="fanduel")]
    return prepare_prices(pd.DataFrame(rows))[0]


def outcomes():
    return {game: {"home": "Home", "away": "Away", "commence_time": start,
                   "home_score": 3, "away_score": 2} for game, start in (
        ("early", "2026-10-19T13:00:00Z"), ("later", "2026-10-24T13:00:00Z"),
    )}


def test_packets_preserve_original_prices_times_and_combine_compatible_markets():
    rows = board() + board(book="fanduel")
    rows += board(market="total", line=4.5, sides=("over", "under"))
    rows += board(book="fanduel", market="total", line=4.5, sides=("over", "under"))
    data, _ = prepare_prices(pd.DataFrame(rows))
    snapshot, = packets(data)
    assert snapshot.captured_at == NOW
    assert len(snapshot.quotes) == 8
    assert len({q.market for q in snapshot.quotes}) == 2
    assert all(q.source_price == "110" and q.decimal_odds == Decimal("2.1") for q in snapshot.quotes)
    assert all(q.quoted_at == q.observed_at == NOW for q in snapshot.quotes)
    assert snapshot.events["example"].commence_time == NOW + timedelta(hours=1)


def test_closing_features_cannot_enter_packet_construction():
    data = source_data()
    original = [s.model_dump_json() for s in packets(data)]
    data["fair_close_prob"] = 1.0
    data["close_price"] = 100000
    data["best_price_flag"] = 1
    assert [s.model_dump_json() for s in packets(data)] == original


def test_score_join_rejects_wrong_teams_and_post_start_observations():
    data = source_data()
    results = outcomes()
    results["early"]["home"] = "Wrong Home"
    results["later"]["commence_time"] = "2026-10-24T11:00:00Z"
    joined = qualify_scores(data, results)
    assert set(joined.game_id) == {"later"}
    assert joined.snapshot_ts.max() == pd.Timestamp("2026-10-19T12:00:00Z")
    assert qualify_scores(data, {}).empty


def test_frozen_cutoff_separates_events_and_never_uses_pre_cutoff_holdout_prices():
    protocol = ResearchProtocol(evaluation_split_at="2026-10-23T04:00:00Z",
                                settlement_delay_seconds=14400, bootstrap_repetitions=20,
                                comparison=config())
    output = evaluate(source_data(), outcomes(), protocol, sensitivities=False)
    early = output["scenarios"]["primary"]["early_period"]
    later = output["scenarios"]["primary"]["later_holdout"]
    assert early["cohort"]["events"] == later["cohort"]["events"] == 1
    assert early["event_time_packets"] == later["event_time_packets"] == 1
    assert later["cohort"]["first_capture"] == "2026-10-24T12:00:00+00:00"
    for period in (early, later):
        trade, = period["policies"]["fixed_fraction"]["trades"]
        start = pd.Timestamp(outcomes()[trade["event_id"]]["commence_time"])
        assert pd.Timestamp(trade["settled_at"]) == start + timedelta(hours=4)
        assert period["paired_uncertainty"]["event_count"] == 1
        assert period["paired_uncertainty"]["roi_difference_percentage_points_95_interval"] == [0, 0]


def test_paired_uncertainty_is_by_event_and_handles_no_turnover():
    policy = {"trades": [{"event_id": "one", "profit": "1", "cost": "10"}]}
    output = {"policies": {"fixed_fraction": policy, "fractional_kelly": policy}}
    value = paired_interval(output, ["one", "no-trades"], 100, 42)
    assert value["event_count"] == 2 and value["traded_event_count"] == 1
    assert value["roi_difference_percentage_points_95_interval"] == [0, 0]
    empty = {"policies": {"fixed_fraction": {"trades": []}, "fractional_kelly": {"trades": []}}}
    assert paired_interval(empty, ["one"], 20, 42)["valid_replicates"] == 0
    assert paired_interval(empty, [], 20, 42)["roi_difference_percentage_points_95_interval"] is None
