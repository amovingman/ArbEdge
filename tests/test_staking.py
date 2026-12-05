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


@pytest.mark.parametrize("case,budget,stake,profit", [(0, "100", "50", "5"), (1, "90", "30", "9")])
def test_rounded_hand_calculated_splits(case, budget, stake, profit):
    from app.staking import allocate

    plan = allocate(candidate_for(case), StakeRequest(budget=budget))
    assert plan.status == "actionable"
    assert plan.stakes == (Decimal(stake),) * len(plan.stakes)
    assert plan.worst_profit == Decimal(profit)


def test_rounding_can_destroy_an_otherwise_positive_return():
    from app.staking import allocate

    candidate = candidate_for()
    request = StakeRequest(
        budget="1", books={leg.sportsbook_id: BookTerms(stake_increment="1") for leg in candidate.legs},
    )
    assert optimize_continuous(candidate, request).worst_profit > 0
    plan = allocate(candidate, request)
    assert plan.status == "no_profit"
    assert plan.worst_profit <= 0


def test_increment_can_make_valid_continuous_bounds_infeasible():
    from app.staking import allocate

    candidate = candidate_for()
    request = StakeRequest(
        budget="10",
        books={leg.sportsbook_id: BookTerms(min_stake="0.1", max_stake="0.9", stake_increment="1") for leg in candidate.legs},
    )
    assert optimize_continuous(candidate, request).status == "continuous_optimal"
    assert allocate(candidate, request).status == "infeasible"


@pytest.mark.parametrize("case", [0, 1])
@pytest.mark.parametrize("seed", range(12))
def test_integer_refinement_matches_exhaustive_small_grid(case, seed):
    import random
    from itertools import product

    from app.staking import allocate

    rng = random.Random(seed)
    candidate = candidate_for(case)
    books = {
        leg.sportsbook_id: BookTerms(
            min_stake=rng.choice(["0", "1"]),
            max_stake=str(rng.randint(2, 5)),
            max_total_stake=str(rng.randint(2, 6)),
            stake_increment=rng.choice(["0.5", "1"]),
            commission_rate=rng.choice(["0", "0.01"]),
            stake_fee_rate=rng.choice(["0", "0.01"]),
        ) for leg in candidate.legs
    }
    request = StakeRequest(budget=str(rng.randint(4, 10)), books=books)
    feasible = []
    for units in product(range(11), repeat=len(candidate.legs)):
        stakes = tuple(Decimal(unit) * books[leg.sportsbook_id].stake_increment for unit, leg in zip(units, candidate.legs))
        if any(
            stake < books[leg.sportsbook_id].min_stake
            or stake > books[leg.sportsbook_id].max_stake
            or stake > books[leg.sportsbook_id].max_total_stake
            for stake, leg in zip(stakes, candidate.legs)
        ):
            continue
        total = sum(stake * (1 + books[leg.sportsbook_id].stake_fee_rate) for stake, leg in zip(stakes, candidate.legs))
        if total > request.budget:
            continue
        profits = [
            stake * (1 + (leg.decimal_odds - 1) * (1 - books[leg.sportsbook_id].commission_rate)) - total
            for stake, leg in zip(stakes, candidate.legs)
        ]
        feasible.append(min(profits))
    plan = allocate(candidate, request)
    if not feasible:
        assert plan.status == "infeasible"
    else:
        assert plan.worst_profit == max(feasible)
        assert plan.status == ("actionable" if max(feasible) > 0 else "no_profit")
        assert plan.total_cost <= request.budget
        for stake, term in zip(plan.stakes, plan.terms):
            assert stake % term.stake_increment == 0


def test_lower_ranked_feasible_combination_is_selected():
    from app.schemas import Quote
    from app.staking import select_allocation

    snapshot = FIXTURE.cases[0].snapshot
    best = candidate_for()
    alternatives = tuple(
        Quote.model_validate({
            **leg.model_dump(), "sportsbook_id": f"alternative-{i}",
            "source_price": "2.05", "decimal_odds": "2.05",
        }) for i, leg in enumerate(best.legs)
    )
    candidates = scan(
        snapshot.model_copy(update={"quotes": snapshot.quotes + alternatives}),
        at=snapshot.captured_at,
    )
    request = StakeRequest(
        budget="100", books={leg.sportsbook_id: BookTerms(max_total_stake="0") for leg in best.legs},
    )
    selection = select_allocation(candidates, request)
    assert len(selection.attempts) > 1
    assert selection.attempts[0].status == "no_profit"
    assert selection.chosen is not None
    assert all(leg.sportsbook_id.startswith("alternative") for leg in selection.chosen.candidate.legs)


def test_rounded_aggregate_cap_with_same_book():
    from app.staking import allocate

    candidate = candidate_for()
    candidate = candidate.model_copy(update={
        "legs": tuple(leg.model_copy(update={"sportsbook_id": "shared"}) for leg in candidate.legs),
    })
    plan = allocate(candidate, StakeRequest(
        budget="100", books={"shared": BookTerms(max_total_stake="9", stake_increment="1")},
    ))
    assert plan.status == "actionable"
    assert sum(plan.stakes) <= 9
    assert plan.stakes == (Decimal(4), Decimal(4))
    assert plan.worst_profit == Decimal("0.4")


def test_solver_failure_is_explicit(monkeypatch):
    from types import SimpleNamespace

    from app.staking import allocate

    monkeypatch.setattr("app.staking.linprog", lambda *args, **kwargs: SimpleNamespace(
        success=False, status=1, message="solver stopped",
    ))
    plan = allocate(candidate_for(), StakeRequest(budget="100"))
    assert plan.status == "solver_error"
    assert plan.stakes == ()


def test_exact_validation_rejects_solver_constraint_violation(monkeypatch):
    from types import SimpleNamespace

    from app.staking import allocate

    monkeypatch.setattr("app.staking.milp", lambda *args, **kwargs: SimpleNamespace(
        success=True, x=[100000, 100000, 0],
    ))
    plan = allocate(candidate_for(), StakeRequest(budget="1"))
    assert plan.status == "solver_error"
    assert plan.stakes == ()
