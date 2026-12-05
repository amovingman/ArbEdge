from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.detection import scan
from app.smoke import ReplayFixture
from app.staking import BookTerms, LegBounds, StakeRequest, optimize_continuous

FIXTURE = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())


def candidate_for(case=0):
    snapshot = FIXTURE.cases[case].snapshot
    candidate, = scan(snapshot, at=snapshot.captured_at)
    return candidate


@pytest.mark.parametrize("case,budget,stake,profit", [(0, "100", "50", "5"), (1, "90", "30", "9")])
def test_continuous_hand_calculated_splits(case, budget, stake, profit):
    plan = optimize_continuous(candidate_for(case), StakeRequest(budget=budget))
    assert plan.status == "continuous_optimal"
    assert all(abs(value - Decimal(stake)) < Decimal("1e-8") for value in plan.stakes)
    assert abs(plan.worst_profit - Decimal(profit)) < Decimal("1e-8")
    assert plan.assumptions
    assert all(term.commission_rate == 0 for term in plan.terms)


def test_binding_book_limit_can_leave_budget_unused():
    candidate = candidate_for()
    terms = {candidate.legs[0].sportsbook_id: BookTerms(max_total_stake="10")}
    plan = optimize_continuous(candidate, StakeRequest(budget="100", books=terms))
    assert abs(plan.total_cost - 20) < Decimal("1e-8")
    assert abs(plan.worst_profit - 1) < Decimal("1e-8")


def test_shared_book_cap_applies_to_all_legs():
    candidate = candidate_for()
    candidate = candidate.model_copy(update={
        "legs": tuple(leg.model_copy(update={"sportsbook_id": "shared"}) for leg in candidate.legs),
    })
    plan = optimize_continuous(candidate, StakeRequest(
        budget="100", books={"shared": BookTerms(max_total_stake="50")},
    ))
    assert abs(sum(plan.stakes) - 50) < Decimal("1e-8")
    assert abs(plan.worst_profit - Decimal("2.5")) < Decimal("1e-8")


def test_stake_fees_are_included_in_budget_and_every_outcome():
    candidate = candidate_for()
    terms = {leg.sportsbook_id: BookTerms(stake_fee_rate="0.01") for leg in candidate.legs}
    plan = optimize_continuous(candidate, StakeRequest(budget="101", books=terms))
    assert abs(plan.total_cost - 101) < Decimal("1e-8")
    assert abs(plan.worst_profit - 4) < Decimal("1e-8")


def test_winning_profit_commission_can_remove_arbitrage():
    candidate = candidate_for()
    terms = {leg.sportsbook_id: BookTerms(commission_rate="0.10") for leg in candidate.legs}
    plan = optimize_continuous(candidate, StakeRequest(budget="100", books=terms))
    assert plan.status == "continuous_optimal"
    assert plan.total_cost == 0
    assert plan.worst_profit == 0


def test_minimum_stakes_can_make_budget_infeasible():
    candidate = candidate_for()
    plan = optimize_continuous(candidate, StakeRequest(
        budget="1", legs={outcome: LegBounds(min_stake="1") for outcome in candidate.market.outcome_ids},
    ))
    assert plan.status == "infeasible"
    assert plan.stakes == ()


@pytest.mark.parametrize("values", [
    {"budget": "-1"}, {"budget": "NaN"},
    {"budget": "10", "books": {"a": {"stake_increment": "0"}}},
    {"budget": "10", "books": {"a": {"commission_rate": "1.1"}}},
    {"budget": "10", "legs": {"home": {"min_stake": "2", "max_stake": "1"}}},
])
def test_invalid_stake_requests(values):
    with pytest.raises(ValidationError):
        StakeRequest.model_validate(values)


def test_explicit_zero_fee_is_distinguished_from_default():
    candidate = candidate_for()
    books = {leg.sportsbook_id: BookTerms(commission_rate="0") for leg in candidate.legs}
    plan = optimize_continuous(candidate, StakeRequest(budget="10", books=books))
    assert all("commission_rate" not in note for note in plan.assumptions)


def test_malformed_candidate_and_unknown_leg_limits_are_rejected():
    candidate = candidate_for()
    with pytest.raises(ValueError, match="one compatible"):
        optimize_continuous(candidate.model_copy(update={"legs": candidate.legs[:1]}), StakeRequest(budget="10"))
    with pytest.raises(ValueError, match="unknown outcomes"):
        optimize_continuous(candidate, StakeRequest(budget="10", legs={"unknown": LegBounds()}))
