"""Constrained paper stake allocation in a single configured currency."""

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, localcontext
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import Field, model_validator
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from app.candidates import Candidate, candidate_order
from app.schemas import Contract, Identifier

Money = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]
Rate = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]


class LegBounds(Contract):
    min_stake: Money = Decimal(0)
    max_stake: Money | None = None

    @model_validator(mode="after")
    def ordered_bounds(self) -> Self:
        if self.max_stake is not None and self.min_stake > self.max_stake:
            raise ValueError("Minimum stake exceeds maximum stake")
        return self


class BookTerms(LegBounds):
    max_total_stake: Money | None = None
    stake_increment: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] = Decimal("0.01")
    commission_rate: Rate = Decimal(0)
    stake_fee_rate: Rate = Decimal(0)


class StakeRequest(Contract):
    budget: Money
    books: dict[Identifier, BookTerms] = Field(default_factory=dict)
    legs: dict[Identifier, LegBounds] = Field(default_factory=dict)


class StakePlan(Contract):
    candidate: Candidate
    status: Literal["continuous_optimal", "actionable", "no_profit", "infeasible", "solver_error"]
    stakes: tuple[Decimal, ...] = ()
    outcome_profits: tuple[Decimal, ...] = ()
    total_cost: Decimal = Decimal(0)
    worst_profit: Decimal = Decimal(0)
    terms: tuple[BookTerms, ...] = ()
    assumptions: tuple[str, ...] = ()
    reason: str


@dataclass
class _Problem:
    terms: tuple[BookTerms, ...]
    minimums: tuple[Decimal, ...]
    maximums: tuple[Decimal, ...]
    payouts: tuple[Decimal, ...]
    costs: tuple[Decimal, ...]
    matrix: np.ndarray
    upper: np.ndarray
    assumptions: tuple[str, ...]


def _problem(candidate: Candidate, request: StakeRequest) -> _Problem:
    if (
        tuple(leg.outcome_id for leg in candidate.legs) != candidate.market.outcome_ids
        or any(leg.market != candidate.market or leg.suspended for leg in candidate.legs)
    ):
        raise ValueError("Candidate must contain one compatible active leg per outcome")
    if set(request.legs) - set(candidate.market.outcome_ids):
        raise ValueError("Leg limits contain unknown outcomes")

    terms = tuple(request.books.get(leg.sportsbook_id, BookTerms()) for leg in candidate.legs)
    bounds = tuple(request.legs.get(leg.outcome_id, LegBounds()) for leg in candidate.legs)
    minimums = tuple(max(term.min_stake, bound.min_stake) for term, bound in zip(terms, bounds))
    maximums = tuple(min(
        request.budget,
        term.max_stake if term.max_stake is not None else request.budget,
        bound.max_stake if bound.max_stake is not None else request.budget,
    ) for term, bound in zip(terms, bounds))
    payouts = tuple(
        1 + (leg.decimal_odds - 1) * (1 - term.commission_rate)
        for leg, term in zip(candidate.legs, terms)
    )
    costs = tuple(1 + term.stake_fee_rate for term in terms)
    size = len(candidate.legs)
    matrix = []
    upper = []
    for index in range(size):
        row = list(costs) + [Decimal(1)]
        row[index] -= payouts[index]
        matrix.append(row)
        upper.append(Decimal(0))
    matrix.append(list(costs) + [Decimal(0)])
    upper.append(request.budget)
    assumptions = []
    for book in sorted({leg.sportsbook_id for leg in candidate.legs}):
        term = request.books.get(book, BookTerms())
        cap = term.max_total_stake
        if cap is not None:
            matrix.append([
                Decimal(leg.sportsbook_id == book) for leg in candidate.legs
            ] + [Decimal(0)])
            upper.append(cap)
        for field in BookTerms.model_fields:
            if field not in term.model_fields_set:
                assumptions.append(f"{book}.{field} defaults to {getattr(term, field)}")
    coefficients = np.asarray(matrix, dtype=np.float64)
    rhs = np.asarray(upper, dtype=np.float64)
    if not np.all(np.isfinite(coefficients)) or not np.all(np.isfinite(rhs)):
        raise ValueError("Allocation inputs exceed the solver's finite numeric range")
    return _Problem(terms, minimums, maximums, payouts, costs, coefficients, rhs, tuple(assumptions))


def _report(
    candidate: Candidate, problem: _Problem, stakes: tuple[Decimal, ...], *,
    status: str, reason: str,
) -> StakePlan:
    total = sum(stake * cost for stake, cost in zip(stakes, problem.costs))
    profits = tuple(stake * payout - total for stake, payout in zip(stakes, problem.payouts))
    return StakePlan(
        candidate=candidate, status=status, stakes=stakes, total_cost=total,
        outcome_profits=profits, worst_profit=min(profits),
        terms=problem.terms, assumptions=problem.assumptions, reason=reason,
    )


def optimize_continuous(candidate: Candidate, request: StakeRequest) -> StakePlan:
    """Maximize minimum net outcome profit before stake-increment rounding."""
    with localcontext(Context(prec=50)):
        problem = _problem(candidate, request)
        if any(low > high for low, high in zip(problem.minimums, problem.maximums)):
            return StakePlan(
                candidate=candidate, status="infeasible", terms=problem.terms,
                assumptions=problem.assumptions, reason="Combined per-leg bounds conflict",
            )
        objective = [0.0] * len(candidate.legs) + [-1.0]
        result = linprog(
            objective, A_ub=problem.matrix, b_ub=problem.upper,
            bounds=list(zip(map(float, problem.minimums), map(float, problem.maximums))) + [(None, None)],
            method="highs",
        )
        if not result.success:
            return StakePlan(
                candidate=candidate, status="infeasible" if result.status == 2 else "solver_error",
                terms=problem.terms, assumptions=problem.assumptions, reason=str(result.message),
            )
        stakes = tuple(Decimal(str(value)) for value in result.x[:-1])
        return _report(
            candidate, problem, stakes, status="continuous_optimal",
            reason="Continuous maximin estimate before increment validation",
        )


def _valid_stakes(
    candidate: Candidate, request: StakeRequest, problem: _Problem, stakes: tuple[Decimal, ...],
) -> bool:
    if any(
        stake < low or stake > high or stake % term.stake_increment != 0
        for stake, low, high, term in zip(stakes, problem.minimums, problem.maximums, problem.terms)
    ):
        return False
    if sum(stake * cost for stake, cost in zip(stakes, problem.costs)) > request.budget:
        return False
    for book, term in request.books.items():
        if term.max_total_stake is not None:
            total = sum(
                stake for leg, stake in zip(candidate.legs, stakes) if leg.sportsbook_id == book
            )
            if total > term.max_total_stake:
                return False
    return True


def allocate(candidate: Candidate, request: StakeRequest) -> StakePlan:
    """Refine the LP onto legal stake increments and validate every outcome."""
    continuous = optimize_continuous(candidate, request)
    if continuous.status != "continuous_optimal":
        return continuous
    with localcontext(Context(prec=50)):
        problem = _problem(candidate, request)
        increments = tuple(term.stake_increment for term in problem.terms)
        minimums = [
            (low / step).to_integral_value(rounding=ROUND_CEILING)
            for low, step in zip(problem.minimums, increments)
        ]
        maximums = [
            (high / step).to_integral_value(rounding=ROUND_FLOOR)
            for high, step in zip(problem.maximums, increments)
        ]
        if any(low > high for low, high in zip(minimums, maximums)):
            return StakePlan(
                candidate=candidate, status="infeasible", terms=problem.terms,
                assumptions=problem.assumptions, reason="No valid stake increments within leg bounds",
            )
        scales = np.asarray([*increments, Decimal(1)], dtype=np.float64)
        lower = np.asarray([*minimums, -np.inf], dtype=np.float64)
        upper = np.asarray([*maximums, np.inf], dtype=np.float64)
        if not np.all(np.isfinite(lower[:-1])) or not np.all(np.isfinite(upper[:-1])):
            raise ValueError("Stake increments exceed the solver's finite numeric range")
        result = milp(
            [0.0] * len(candidate.legs) + [-1.0],
            integrality=[1] * len(candidate.legs) + [0],
            bounds=Bounds(lower, upper),
            constraints=LinearConstraint(problem.matrix * scales, -np.inf, problem.upper),
            options={"mip_rel_gap": 0.0, "time_limit": 10.0},
        )
        if not result.success:
            return StakePlan(
                candidate=candidate, status="infeasible" if result.status == 2 else "solver_error",
                terms=problem.terms, assumptions=problem.assumptions, reason=str(result.message),
            )
        stakes = tuple(
            Decimal(round(value)) * step for value, step in zip(result.x[:-1], increments)
        )
        if not _valid_stakes(candidate, request, problem, stakes):
            return StakePlan(
                candidate=candidate, status="solver_error", terms=problem.terms,
                assumptions=problem.assumptions, reason="Increment solution violates exact constraints",
            )
        plan = _report(
            candidate, problem, stakes, status="no_profit",
            reason="Recalculated profit is nonpositive after increments and modeled costs",
        )
        if plan.worst_profit > 0:
            return plan.model_copy(update={
                "status": "actionable",
                "reason": "Every outcome has positive profit after increments and modeled costs",
            })
        return plan


class AllocationSelection(Contract):
    chosen: StakePlan | None
    attempts: tuple[StakePlan, ...]


def select_allocation(candidates: tuple[Candidate, ...], request: StakeRequest) -> AllocationSelection:
    attempts = []
    for candidate in sorted(candidates, key=candidate_order):
        plan = allocate(candidate, request)
        attempts.append(plan)
        if plan.status == "actionable":
            return AllocationSelection(chosen=plan, attempts=tuple(attempts))
    return AllocationSelection(chosen=None, attempts=tuple(attempts))
