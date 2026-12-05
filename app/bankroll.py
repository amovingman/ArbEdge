"""Pure paper allocation with explicit binary execution-risk assumptions."""

from decimal import Context, Decimal, localcontext
from threading import Lock
from typing import Literal

from pydantic import Field, model_validator

from app.candidates import Candidate, candidate_order
from app.schemas import Contract, Identifier, Snapshot
from app.staking import BookTerms, LegBounds, Money, Rate, StakePlan, StakeRequest, allocate


class ExecutionRisk(Contract):
    success_probability: Rate
    failure_loss_fraction: Rate


class PaperPolicy(Contract):
    bankroll: Money
    execution: ExecutionRisk | None = None
    mode: Literal["fractional_kelly", "fixed_fraction"] = "fractional_kelly"
    kelly_fraction: Rate = Decimal("0.25")
    fixed_fraction: Rate = Decimal("0.01")
    per_event_fraction: Rate = Decimal("0.02")
    aggregate_fraction: Rate = Decimal("0.10")
    existing_event_exposure: dict[Identifier, Money] = Field(default_factory=dict)
    existing_book_stakes: dict[Identifier, Money] = Field(default_factory=dict)

    @model_validator(mode="after")
    def coherent_exposure(self):
        with localcontext(Context(prec=50)):
            if sum(self.existing_book_stakes.values()) > sum(self.existing_event_exposure.values()):
                raise ValueError("Existing stake principal exceeds recorded cost exposure")
        return self


class PaperConfig(Contract):
    policy: PaperPolicy
    books: dict[Identifier, BookTerms] = Field(default_factory=dict)
    legs: dict[Identifier, LegBounds] = Field(default_factory=dict)


class BudgetDecision(Contract):
    modeled_success_return: Decimal
    full_kelly_fraction: Decimal
    fixed_fraction_budget: Decimal
    budget: Decimal
    reason: str


class PaperAttempt(Contract):
    plan: StakePlan
    decision: BudgetDecision
    status: Literal["accepted", "allocation_rejected", "risk_rejected"]
    reason: str


class PortfolioResult(Contract):
    policy: PaperPolicy
    allocations: tuple[StakePlan, ...]
    attempts: tuple[PaperAttempt, ...]
    new_exposure: Decimal
    event_exposure: dict[str, Decimal]
    book_stakes: dict[str, Decimal]
    reason: str


def _capacity(policy: PaperPolicy, event_used: Decimal, total_used: Decimal) -> Decimal:
    return max(Decimal(0), min(
        policy.bankroll * policy.per_event_fraction - event_used,
        policy.bankroll * policy.aggregate_fraction - total_used,
        policy.bankroll - total_used,
    ))


def budget_decision(
    success_return: Decimal, policy: PaperPolicy, *,
    event_used: Decimal = Decimal(0), total_used: Decimal = Decimal(0),
) -> BudgetDecision:
    """Binary payoff model uses +r on success and -L on execution failure."""
    with localcontext(Context(prec=50)):
        if (
            not all(value.is_finite() for value in (success_return, event_used, total_used))
            or event_used < 0 or total_used < 0
        ):
            raise ValueError("Budget inputs must be finite with nonnegative exposures")
        capacity = _capacity(policy, event_used, total_used)
        baseline = min(capacity, max(Decimal(0), policy.bankroll * policy.fixed_fraction - event_used))
        if policy.execution is None:
            return BudgetDecision(
                modeled_success_return=success_return, full_kelly_fraction=0,
                fixed_fraction_budget=0, budget=0, reason="Execution-risk model is missing",
            )
        p = policy.execution.success_probability
        loss = policy.execution.failure_loss_fraction
        full_kelly = Decimal(0)
        if success_return > 0:
            if loss == 0:
                full_kelly = Decimal(p > 0)
            else:
                full_kelly = max(Decimal(0), min(Decimal(1),
                    (p * success_return - (1 - p) * loss) / (success_return * loss),
                ))
        target = policy.bankroll * policy.kelly_fraction * full_kelly
        budget = min(capacity, max(Decimal(0), target - event_used))
        if policy.mode == "fixed_fraction":
            budget = baseline
        return BudgetDecision(
            modeled_success_return=success_return, full_kelly_fraction=full_kelly,
            fixed_fraction_budget=baseline, budget=budget,
            reason="Binary execution model and exposure caps applied",
        )


def allocate_portfolio(candidates: tuple[Candidate, ...], config: PaperConfig, *,
                       max_refinements: int = 0) -> PortfolioResult:
    """Greedily reserve one actionable candidate per event in detector rank order."""
    if not 0 <= max_refinements <= 32:
        raise ValueError("Budget refinements must be between zero and 32")
    with localcontext(Context(prec=50)):
        policy = config.policy
        event_exposure = dict(policy.existing_event_exposure)
        book_stakes = dict(policy.existing_book_stakes)
        total_used = sum(event_exposure.values(), Decimal(0))
        initial_used = total_used
        allocations = []
        attempts = []
        selected_events = set()
        if policy.execution is None:
            return PortfolioResult(
                policy=policy, allocations=(), attempts=(), new_exposure=0,
                event_exposure=event_exposure, book_stakes=book_stakes,
                reason="Zero new exposure because execution-risk model is missing",
            )
        outcomes = {outcome for candidate in candidates for outcome in candidate.market.outcome_ids}
        if set(config.legs) - outcomes and candidates:
            raise ValueError("Leg limits contain unknown outcomes")
        for candidate in sorted(candidates, key=candidate_order):
            event = candidate.market.event_id
            if event in selected_events:
                continue
            event_used = event_exposure.get(event, Decimal(0))
            capacity = _capacity(policy, event_used, total_used)
            if capacity == 0:
                continue
            terms = {
                book: term.model_copy(update={
                    "max_total_stake": max(Decimal(0), term.max_total_stake - book_stakes.get(book, Decimal(0))),
                }) if term.max_total_stake is not None else term
                for book, term in config.books.items()
            }
            limits = {outcome: limit for outcome, limit in config.legs.items() if outcome in candidate.market.outcome_ids}
            probe = allocate(candidate, StakeRequest(budget=capacity, books=terms, legs=limits))
            roi = probe.worst_profit / probe.total_cost if probe.total_cost else Decimal(0)
            decision = budget_decision(roi, policy, event_used=event_used, total_used=total_used)
            if probe.status != "actionable" or decision.budget == 0:
                attempts.append(PaperAttempt(
                    plan=probe, decision=decision, status="allocation_rejected",
                    reason="No positive rounded allocation within the modeled risk budget",
                ))
                continue
            accepted = False
            for refinement in range(max_refinements + 1):
                plan = allocate(candidate, StakeRequest(budget=decision.budget, books=terms, legs=limits))
                if plan.status != "actionable":
                    attempts.append(PaperAttempt(
                        plan=plan, decision=decision, status="allocation_rejected", reason=plan.reason,
                    ))
                    break
                actual_roi = plan.worst_profit / plan.total_cost
                actual_decision = budget_decision(
                    actual_roi, policy, event_used=event_used, total_used=total_used,
                )
                if plan.total_cost <= actual_decision.budget:
                    accepted = True
                    break
                attempts.append(PaperAttempt(
                    plan=plan, decision=actual_decision, status="risk_rejected",
                    reason="Rounded allocation exceeds the budget recomputed from its realized modeled return",
                ))
                if refinement < max_refinements:
                    decision = actual_decision.model_copy(update={
                        "budget": min(decision.budget, actual_decision.budget) * Decimal("0.95"),
                    })
            if not accepted:
                continue
            allocations.append(plan)
            attempts.append(PaperAttempt(
                plan=plan, decision=actual_decision, status="accepted", reason="Paper exposure reserved",
            ))
            selected_events.add(event)
            total_used += plan.total_cost
            event_exposure[event] = event_used + plan.total_cost
            for leg, stake in zip(candidate.legs, plan.stakes):
                book_stakes[leg.sportsbook_id] = book_stakes.get(leg.sportsbook_id, Decimal(0)) + stake
        return PortfolioResult(
            policy=policy, allocations=tuple(allocations), attempts=tuple(attempts),
            new_exposure=total_used - initial_used, event_exposure=event_exposure,
            book_stakes=book_stakes,
            reason="Paper allocations computed from supplied execution assumptions",
        )


class PaperSession:
    """Reserve paper exposure across polls in one process, with replay deduplication."""

    def __init__(self, config: PaperConfig):
        self._config = config.model_copy(deep=True)
        self._receipts: dict[str, tuple[str, PortfolioResult]] = {}
        self._lock = Lock()
        self._captured_at = None

    @property
    def config(self) -> PaperConfig:
        with self._lock:
            return self._config.model_copy(deep=True)

    def allocate(self, snapshot: Snapshot, candidates: tuple[Candidate, ...]) -> PortfolioResult:
        canonical = snapshot.model_copy(update={
            "quotes": tuple(sorted(snapshot.quotes, key=lambda quote: quote.model_dump_json())),
        })
        payload = canonical.model_dump_json()
        available = set(snapshot.quotes)
        if any(leg not in available for candidate in candidates for leg in candidate.legs):
            raise ValueError("Candidate legs must belong to the supplied snapshot")
        with self._lock:
            previous = self._receipts.get(snapshot.snapshot_id)
            if previous is not None:
                if previous[0] != payload:
                    raise ValueError("Paper snapshot ID reused with different content")
                return previous[1].model_copy(deep=True)
            if self._captured_at is not None and snapshot.captured_at < self._captured_at:
                raise ValueError("Out-of-order paper snapshot")
            result = allocate_portfolio(candidates, self._config)
            policy = self._config.policy.model_copy(update={
                "existing_event_exposure": dict(result.event_exposure),
                "existing_book_stakes": dict(result.book_stakes),
            })
            self._config = self._config.model_copy(update={"policy": policy})
            self._receipts[snapshot.snapshot_id] = (payload, result.model_copy(deep=True))
            self._captured_at = snapshot.captured_at
            return result
