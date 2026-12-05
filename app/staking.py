"""Constrained paper stake allocation in a single configured currency."""

from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import Annotated, Literal, Self

import numpy as np
from pydantic import Field, model_validator
from scipy.optimize import linprog

from app.candidates import Candidate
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
