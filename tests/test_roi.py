from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.bankroll import ExecutionRisk
from app.detection import scan
from app.roi import (
    ComparisonConfig,
    Settlement,
    compare,
    execution_success,
    roi_difference,
    successful_payout,
    winning_outcome,
)
from app.schemas import EventInfo, MarketKey, Quote, Snapshot
from app.staking import BookTerms, StakeRequest, allocate

NOW = datetime(2026, 10, 19, 12, tzinfo=UTC)


def packet(event="example", *, at=NOW, price="2.10", market_type="moneyline", line=None,
           outcomes=("home", "away"), snapshot_id=None):
    market = MarketKey(event_id=event, market_type=market_type, period="full_game",
                       settlement_rules="assumed_test_rules", line=line, outcome_ids=outcomes)
    return Snapshot(
        schema_version=1, snapshot_id=snapshot_id or f"{event}-{at.isoformat()}", captured_at=at,
        quotes=tuple(Quote(market=market, sportsbook_id=f"book-{i}", outcome_id=outcome,
                           decimal_odds=price, source_price=price, source_format="decimal",
                           quoted_at=at, observed_at=at) for i, outcome in enumerate(market.outcome_ids)),
    )


def result(event="example", *, start=NOW + timedelta(hours=1), end=NOW + timedelta(hours=2), home=1, away=0):
    return Settlement(event_id=event, commence_time=start, settled_at=end, home_score=home, away_score=away)


def config(**kwargs):
    return ComparisonConfig(bankroll="1000", execution=ExecutionRisk(success_probability=1, failure_loss_fraction=1),
                            terms=BookTerms(), **kwargs)


def test_hand_calculated_roi_is_distinct_from_bankroll_growth():
    output = compare([packet()], {"example": result()}, config())
    fixed, kelly = output["policies"].values()
    assert Decimal(fixed["total_cost_turnover"]) == 10
    assert Decimal(fixed["profit"]) == Decimal("0.50")
    assert Decimal(kelly["total_cost_turnover"]) == 20
    assert Decimal(kelly["profit"]) == 1
    assert Decimal(fixed["roi_percent"]) == Decimal(kelly["roi_percent"]) == 5
    assert Decimal(fixed["bankroll_return_percent"]) == Decimal("0.05")
    assert Decimal(kelly["bankroll_return_percent"]) == Decimal("0.10")
    assert Decimal(output["roi_difference"]["relative_improvement_percent"]) == 0


def test_pending_capital_cannot_be_reused_and_releases_before_next_decision():
    cfg = config(fixed_fraction="0.1", per_event_fraction="0.1", aggregate_fraction="0.1")
    end = NOW + timedelta(minutes=2)
    results = {"first": result("first", start=NOW + timedelta(minutes=1), end=end),
               "second": result("second", start=NOW + timedelta(hours=1))}
    packets = [packet("first"), packet("second", at=NOW + timedelta(seconds=30)), packet("second", at=end)]
    fixed = compare(packets, results, cfg)["policies"]["fixed_fraction"]
    assert fixed["trade_count"] == 2 and fixed["open_positions"] == 0
    assert fixed["trades"][1]["entered_at"] == end.isoformat()
    assert Decimal(fixed["total_cost_turnover"]) == Decimal("200.50")
    assert Decimal(fixed["ending_cash"]) == Decimal("1010.025")
    for point in fixed["equity_curve"]:
        assert Decimal(point["cash"]) >= 0
        assert Decimal(point["cash"]) + Decimal(point["reserved_principal"]) == Decimal(point["equity"])


def test_fees_rounding_and_actual_outcome_have_hand_checked_payout():
    candidate, = scan(packet(price="2.20"), at=NOW)
    plan = allocate(candidate, StakeRequest(budget="10.01", books={
        leg.sportsbook_id: BookTerms(stake_fee_rate="0.001") for leg in candidate.legs
    }))
    assert plan.stakes == (Decimal(5), Decimal(5))
    assert plan.total_cost == Decimal("10.01")
    assert successful_payout(plan, result()) == 11
    assert successful_payout(plan, result()) - plan.total_cost == Decimal("0.99")
    assert successful_payout(plan, result(home=0, away=1)) == 11
    assert successful_payout(plan, result(home=1, away=1)) == 10


def test_fees_reduce_cash_and_equity_at_entry_and_net_profit_at_settlement():
    cfg = ComparisonConfig(bankroll="1000", execution=ExecutionRisk(success_probability=1, failure_loss_fraction=1),
                           terms=BookTerms(stake_fee_rate="0.001"), fixed_fraction="0.01001")
    fixed = compare([packet(price="2.20")], {"example": result()}, cfg)["policies"]["fixed_fraction"]
    entry = fixed["equity_curve"][0]
    assert Decimal(entry["cash"]) == Decimal("989.99")
    assert Decimal(entry["reserved_principal"]) == 10
    assert Decimal(entry["equity"]) == Decimal("999.99")
    assert Decimal(fixed["stake_fees"]) == Decimal("0.01")
    assert Decimal(fixed["profit"]) == Decimal("0.99")
    assert Decimal(fixed["ending_cash"]) == Decimal("1000.99")
    assert Decimal(fixed["max_drawdown_percent"]) == Decimal("0.001")


def test_single_book_underround_is_not_a_cross_book_comparison_position():
    original = packet()
    same_book = original.model_copy(update={"quotes": tuple(q.model_copy(update={
        "sportsbook_id": "one-book",
    }) for q in original.quotes)})
    output = compare([same_book], {"example": result()}, config())
    assert all(policy["trade_count"] == 0 for policy in output["policies"].values())


@pytest.mark.parametrize("market_type,outcomes,line,home,away,expected", [
    ("moneyline", ("home", "away"), None, 1, 1, None),
    ("moneyline", ("home", "away", "draw"), None, 1, 1, "draw"),
    ("moneyline", ("home", "away"), None, 1, 3, "away"),
    ("total", ("over", "under"), "4.5", 3, 2, "over"),
    ("total", ("over", "under"), "5.5", 3, 2, "under"),
])
def test_score_settlement(market_type, outcomes, line, home, away, expected):
    market = packet(market_type=market_type, outcomes=outcomes, line=line).quotes[0].market
    assert winning_outcome(market, result(home=home, away=away)) == expected


def test_unsupported_integer_total_and_invalid_settlement_calendar_fail():
    market = packet(market_type="total", outcomes=("over", "under"), line="5").quotes[0].market
    with pytest.raises(ValueError, match="half-point"):
        winning_outcome(market, result())
    with pytest.raises(ValueError, match="follow"):
        result(end=NOW)


def test_execution_draws_are_shared_between_policies_and_failure_debits_cost():
    cfg = ComparisonConfig(bankroll="1000", execution=ExecutionRisk(success_probability="0.5", failure_loss_fraction=1),
                           terms=BookTerms(), seed=1729)
    event = next(f"event-{i}" for i in range(30) if not execution_success(f"event-{i}", cfg))
    output = compare([packet(event, price="6")], {event: result(event)}, cfg)
    for policy in output["policies"].values():
        assert policy["trade_count"] == 1
        assert policy["trades"][0]["execution_success"] is False
        cost = Decimal(policy["total_cost_turnover"])
        assert Decimal(policy["ending_cash"]) == 1000 - cost
        assert Decimal(policy["roi_percent"]) == -100
        assert Decimal(policy["max_drawdown_percent"]) == cost / 10


def test_missing_results_and_nonpositive_expected_edge_do_not_manufacture_returns():
    missing = compare([packet()], {}, config())
    assert missing["policies"]["fixed_fraction"]["roi_percent"] is None
    cfg = ComparisonConfig(execution=ExecutionRisk(success_probability="0.5", failure_loss_fraction=1))
    output = compare([packet()], {"example": result()}, cfg)
    assert all(policy["trade_count"] == 0 for policy in output["policies"].values())
    assert output["roi_difference"]["relative_improvement_percent"] is None


def test_repeated_snapshots_and_overlapping_event_opportunities_never_rebet():
    first = packet()
    repeated = first.model_copy(update={"quotes": tuple(reversed(first.quotes))})
    later = packet(at=NOW + timedelta(minutes=1))
    output = compare([first, repeated, later], {"example": result()}, config())
    assert output["event_time_packets"] == 2
    assert all(policy["trade_count"] == 1 for policy in output["policies"].values())


def test_replay_rejects_conflicting_ids_and_chronological_regression():
    first = packet()
    with pytest.raises(ValueError, match="reused"):
        compare([first, packet(price="2.20", snapshot_id=first.snapshot_id)], {"example": result()}, config())
    with pytest.raises(ValueError, match="chronological"):
        compare([packet(at=NOW + timedelta(minutes=1)), first], {"example": result()}, config())


def test_future_quotes_and_prices_crossing_start_during_delay_cannot_enter():
    original = packet()
    future = original.model_copy(update={"quotes": tuple(q.model_copy(update={
        "observed_at": NOW + timedelta(seconds=1), "quoted_at": NOW + timedelta(seconds=1),
    }) for q in original.quotes)})
    assert compare([future], {"example": result()}, config())["policies"]["fixed_fraction"]["trade_count"] == 0
    crossing = original.model_copy(update={"events": {"example": EventInfo(
        home_team="Home", away_team="Away", commence_time=NOW + timedelta(seconds=1),
    )}})
    assert compare([crossing], {"example": result()}, config())["policies"]["fixed_fraction"]["trade_count"] == 0


def test_final_scores_cannot_change_the_pre_settlement_entry_decision():
    home = compare([packet()], {"example": result()}, config())
    away = compare([packet()], {"example": result(home=0, away=3)}, config())
    for mode in home["policies"]:
        a, b = home["policies"][mode]["trades"][0], away["policies"][mode]["trades"][0]
        assert (a["entered_at"], a["stakes"], a["books"]) == (b["entered_at"], b["stakes"], b["books"])


@pytest.mark.parametrize("baseline", [None, "0", "-5"])
def test_relative_roi_is_undefined_for_missing_or_nonpositive_baseline(baseline):
    assert roi_difference({"roi_percent": baseline}, {"roi_percent": "5"})["relative_improvement_percent"] is None
