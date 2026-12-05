import hashlib
import json
from datetime import timedelta

import pytest

from app.backtest import DATA, ReplayConfig, load_board, replay
from app.schemas import MarketKey, Quote
from app.workloads import AT


def price(outcome, at, odds="2.1"):
    return Quote(
        market=MarketKey(event_id="history-test", market_type="moneyline", period="full_game",
                         settlement_rules="test", outcome_ids=("a", "b")),
        sportsbook_id=f"book-{outcome}", outcome_id=outcome,
        decimal_odds=odds, source_price=odds, source_format="decimal",
        quoted_at=at, observed_at=at,
    )


def config(**kwargs):
    return ReplayConfig(cadence_seconds=1, freshness_seconds=2, execution_delay_seconds=0,
                        success_probability="1", **kwargs)


def run(quotes, **kwargs):
    return replay(tuple(quotes), {"history-test": AT + timedelta(seconds=100)}, config(**kwargs))


def test_real_board_hash_coverage_and_ambiguous_contract_exclusions():
    provenance = json.loads((DATA.parent / "provenance.json").read_text())
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == provenance["sha256"]
    quotes, starts, selection = load_board(DATA)
    assert len(quotes) == 60
    assert len(starts) == 2
    assert len({q.sportsbook_id for q in quotes}) == 11
    assert all(q.market.outcome_ids == ("away", "draw", "home") for q in quotes)
    assert selection["input_rows"] == 6132
    assert selection["excluded_rows"] == 6072
    assert not selection["excluded_groups"]
    assert not {"kalshi", "novig", "sx_bet", "polymarket"} & {q.sportsbook_id for q in quotes}


def test_future_rows_are_never_visible_before_availability_and_expire_at_boundary():
    result = run([price("a", AT), price("b", AT + timedelta(seconds=2))])
    by_second = {i: s["raw_detections"] for i, s in enumerate(result["scans"])}
    assert by_second[0] == by_second[1] == 0
    assert by_second[2] == 1
    assert by_second[3] == 0
    assert result["unique_episodes"] == 1
    assert result["episodes"][0]["sampled_model_span_seconds"] == 0
    assert all(o["leg_observed_at"][1] <= o["at"] for o in result["observations"])


def test_contiguous_assignments_deduplicate_and_absence_opens_a_new_episode():
    quotes = [price("a", AT), price("b", AT),
              price("a", AT + timedelta(seconds=2), "1.8"),
              price("a", AT + timedelta(seconds=3)), price("b", AT + timedelta(seconds=3))]
    result = run(quotes)
    assert result == run(quotes[::-1])
    assert result["raw_detections"] == 5
    assert result["unique_episodes"] == result["modeled_feasible_episodes"] == 2
    assert [e["observations"] for e in result["episodes"]] == [2, 3]
    assert result["episodes"][0]["first_absent_scan_at"] == (AT + timedelta(seconds=2)).isoformat()


def test_execution_risk_can_reject_stake_feasible_episodes():
    quotes = (price("a", AT), price("b", AT))
    result = replay(quotes, {"history-test": AT + timedelta(seconds=100)},
                    ReplayConfig(cadence_seconds=1, freshness_seconds=2, success_probability="0"))
    assert result["raw_detections"] == 3
    assert result["stake_status_counts"] == {"actionable": 3}
    assert result["modeled_feasible_episodes"] == 0


def test_started_events_and_execution_delay_are_excluded():
    quotes = (price("a", AT), price("b", AT))
    result = replay(quotes, {"history-test": AT}, config())
    assert result["raw_detections"] == 0
    result = replay(quotes, {"history-test": AT + timedelta(seconds=1)},
                    ReplayConfig(cadence_seconds=1, freshness_seconds=2, execution_delay_seconds=1))
    assert result["raw_detections"] == 1
    assert result["modeled_feasible_episodes"] == 0


def test_duplicate_observation_is_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        run([price("a", AT), price("a", AT), price("b", AT)])


def test_replay_cli_is_reproducible_and_checks_input_hash(tmp_path):
    import subprocess
    import sys

    paths = [tmp_path / f"result-{i}.json" for i in range(2)]
    for path in paths:
        subprocess.run([sys.executable, "-m", "app.backtest", "--output", str(path)],
                       capture_output=True, text=True, check=True)
    assert paths[0].read_bytes() == paths[1].read_bytes()
    result = json.loads(paths[0].read_text())
    assert (result["raw_detections"], result["unique_episodes"],
            result["modeled_feasible_episodes"]) == (104, 52, 50)
    bad = tmp_path / DATA.name
    bad.write_text("changed")
    (tmp_path / "provenance.json").write_bytes((DATA.parent / "provenance.json").read_bytes())
    completed = subprocess.run([sys.executable, "-m", "app.backtest", "--input", str(bad),
                                "--output", str(paths[0])], capture_output=True, text=True, check=False)
    assert completed.returncode != 0
    assert "hash does not match" in completed.stderr


def test_ambiguous_book_group_is_dropped_instead_of_choosing_a_price(tmp_path):
    import pandas as pd

    board = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    selected = (board.market_type == "moneyline") & (board.sportsbook == "pinnacle")
    index = board[selected].index[0]
    board.loc[index, "selection"] = "Unknown team contract"
    path = tmp_path / "board.csv"
    board.to_csv(path, index=False)
    quotes, _, selection = load_board(path)
    assert len(quotes) == 57
    assert len(selection["excluded_groups"]) == 1
    assert selection["excluded_groups"][0]["book"] == "pinnacle"
