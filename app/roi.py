"""Chronological paper portfolio accounting with matched allocation policies."""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.bankroll import ExecutionRisk, PaperConfig, PaperPolicy, allocate_portfolio
from app.detection import scan
from app.schemas import Contract, Identifier, MarketKey, Snapshot
from app.staking import BookTerms, Money, Rate, StakePlan


class Settlement(Contract):
    event_id: Identifier
    commence_time: AwareDatetime
    settled_at: AwareDatetime
    home_score: int = Field(ge=0, strict=True)
    away_score: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def chronological(self):
        if self.settled_at <= self.commence_time:
            raise ValueError("Settlement must follow event start")
        return self


class ComparisonConfig(Contract):
    bankroll: Money = Decimal(10000)
    execution: ExecutionRisk = ExecutionRisk(success_probability="0.99", failure_loss_fraction="1")
    kelly_fraction: Rate = Decimal("0.25")
    fixed_fraction: Rate = Decimal("0.01")
    per_event_fraction: Rate = Decimal("0.02")
    aggregate_fraction: Rate = Decimal("0.10")
    terms: BookTerms = BookTerms(min_stake="1", max_stake="1000", max_total_stake="2000",
                               stake_increment="0.01", stake_fee_rate="0.001")
    max_age_seconds: int = Field(default=120, ge=0)
    execution_delay_seconds: int = Field(default=1, ge=0)
    seed: int = 1729

    @model_validator(mode="after")
    def consistent_failure_cost(self):
        fee_share = self.terms.stake_fee_rate / (1 + self.terms.stake_fee_rate)
        if self.execution.success_probability < 1 and self.execution.failure_loss_fraction < fee_share:
            raise ValueError("Failure loss must cover the nonrefunded stake fees")
        return self


def winning_outcome(market: MarketKey, result: Settlement) -> str | None:
    if market.market_type == "moneyline":
        if set(market.outcome_ids) not in ({"home", "away"}, {"home", "away", "draw"}):
            raise ValueError("Unsupported moneyline outcomes")
        if result.home_score == result.away_score:
            return "draw" if "draw" in market.outcome_ids else None
        return "home" if result.home_score > result.away_score else "away"
    if market.market_type == "total" and set(market.outcome_ids) == {"over", "under"}:
        if market.line is None or market.line <= 0 or market.line % 1 != Decimal("0.5"):
            raise ValueError("Comparison totals must have a positive half-point line")
        return "over" if result.home_score + result.away_score > market.line else "under"
    raise ValueError("Unsupported settlement market")


def successful_payout(plan: StakePlan, result: Settlement) -> Decimal:
    outcome = winning_outcome(plan.candidate.market, result)
    if outcome is None:
        return sum(plan.stakes, Decimal(0))  # Two-way moneyline tie: principal refunded, fees retained.
    index = plan.candidate.market.outcome_ids.index(outcome)
    return plan.total_cost + plan.outcome_profits[index]


def execution_success(event: str, config: ComparisonConfig) -> bool:
    digest = hashlib.sha256(f"{config.seed}:{event}".encode()).digest()
    with localcontext(Context(prec=100)):
        threshold = int(config.execution.success_probability * (2 ** 256))
    return int.from_bytes(digest, "big") < threshold


@dataclass(frozen=True)
class _Position:
    plan: StakePlan
    entered_at: datetime

    @property
    def principal(self):
        return sum(self.plan.stakes, Decimal(0))


class PaperLedger:
    """No re-entry per event; pending stake principal stays locked until settlement."""

    def __init__(self, mode: Literal["fixed_fraction", "fractional_kelly"], config: ComparisonConfig,
                 *, minimum_net_return: Decimal = Decimal(0), allocation_refinements: int = 0):
        if not minimum_net_return.is_finite() or not 0 <= minimum_net_return <= 1:
            raise ValueError("Minimum net return must be finite and between zero and one")
        self.mode, self.config = mode, config
        self.minimum_net_return = minimum_net_return
        self.allocation_refinements = allocation_refinements
        self.cash = config.bankroll
        self.pending: dict[str, _Position] = {}
        self.entered: set[str] = set()
        self.trades: list[dict] = []
        self.curve: list[dict] = []
        self.peak_equity = config.bankroll
        self.max_drawdown = Decimal(0)
        self.peak_reserved = Decimal(0)
        self.turnover = Decimal(0)
        self.stake_turnover = Decimal(0)
        self.fees = Decimal(0)
        self.rejected_allocations = 0

    @property
    def reserved(self):
        return sum((position.principal for position in self.pending.values()), Decimal(0))

    @property
    def equity(self):
        return self.cash + self.reserved

    def _mark(self, at: datetime):
        self.peak_equity = max(self.peak_equity, self.equity)
        drawdown = (self.peak_equity - self.equity) / self.peak_equity if self.peak_equity else Decimal(0)
        self.max_drawdown = max(self.max_drawdown, drawdown)
        self.peak_reserved = max(self.peak_reserved, self.reserved)
        self.curve.append({"at": at.isoformat(), "cash": str(self.cash),
                           "reserved_principal": str(self.reserved), "equity": str(self.equity)})

    def execution_succeeds(self, event: str) -> bool:
        """Overridable for exact scenario analysis; default retains frozen seeded draws."""
        return execution_success(event, self.config)

    def settle_through(self, at: datetime, results: dict[str, Settlement]):
        ready = sorted((results[event].settled_at, event) for event in self.pending
                       if results[event].settled_at <= at)
        for moment, event in ready:
            position = self.pending.pop(event)
            plan = position.plan
            success = self.execution_succeeds(event)
            payout = successful_payout(plan, results[event]) if success else (
                plan.total_cost * (1 - self.config.execution.failure_loss_fraction)
            )
            self.cash += payout
            self.trades.append({
                "event_id": event, "entered_at": position.entered_at.isoformat(),
                "settled_at": moment.isoformat(), "market": plan.candidate.market.model_dump(mode="json"),
                "books": [leg.sportsbook_id for leg in plan.candidate.legs],
                "source_observed_at": [leg.observed_at.isoformat() for leg in plan.candidate.legs],
                "stakes": list(map(str, plan.stakes)), "cost": str(plan.total_cost),
                "stake_principal": str(position.principal), "execution_success": success,
                "winning_outcome": winning_outcome(plan.candidate.market, results[event]),
                "payout": str(payout), "profit": str(payout - plan.total_cost),
            })
            self._mark(moment)

    def consider(self, candidates, at: datetime, results: dict[str, Settlement]):
        risk = self.config.execution
        eligible = tuple(candidate for candidate in candidates if (
            candidate.market.event_id in results and candidate.market.event_id not in self.entered
            and at + timedelta(seconds=self.config.execution_delay_seconds) < results[candidate.market.event_id].commence_time
            and all(at + timedelta(seconds=self.config.execution_delay_seconds) - leg.quoted_at
                    <= timedelta(seconds=self.config.max_age_seconds) for leg in candidate.legs)
            and risk.success_probability * candidate.theoretical_return
            > (1 - risk.success_probability) * risk.failure_loss_fraction
            and candidate.theoretical_return >= self.minimum_net_return
        ))
        if not eligible:
            return
        exposure = {event: position.principal for event, position in self.pending.items()}
        book_stakes = {}
        for position in self.pending.values():
            for leg, stake in zip(position.plan.candidate.legs, position.plan.stakes):
                book_stakes[leg.sportsbook_id] = book_stakes.get(leg.sportsbook_id, Decimal(0)) + stake
        policy = PaperPolicy(
            bankroll=self.equity, mode=self.mode, execution=risk,
            kelly_fraction=self.config.kelly_fraction, fixed_fraction=self.config.fixed_fraction,
            per_event_fraction=self.config.per_event_fraction, aggregate_fraction=self.config.aggregate_fraction,
            existing_event_exposure=exposure, existing_book_stakes=book_stakes,
        )
        receipt = allocate_portfolio(eligible, PaperConfig(policy=policy, books={
            leg.sportsbook_id: self.config.terms for candidate in eligible for leg in candidate.legs
        }), max_refinements=self.allocation_refinements)
        self.rejected_allocations += sum(attempt.status != "accepted" for attempt in receipt.attempts)
        for plan in receipt.allocations:
            expected = risk.success_probability * plan.worst_profit - (
                (1 - risk.success_probability) * risk.failure_loss_fraction * plan.total_cost
            )
            if expected <= 0 or plan.worst_profit / plan.total_cost < self.minimum_net_return:
                self.rejected_allocations += 1
                continue
            if plan.total_cost > self.cash:
                raise ValueError("Paper allocation exceeds available cash")
            event = plan.candidate.market.event_id
            self.cash -= plan.total_cost
            self.turnover += plan.total_cost
            principal = sum(plan.stakes, Decimal(0))
            self.stake_turnover += principal
            self.fees += plan.total_cost - principal
            self.pending[event] = _Position(plan, at)
            self.entered.add(event)
            self._mark(at)

    def summary(self) -> dict:
        profit = self.cash - self.config.bankroll if not self.pending else self.equity - self.config.bankroll
        return {
            "policy": self.mode, "initial_bankroll": str(self.config.bankroll),
            "ending_cash": str(self.cash), "ending_equity": str(self.equity), "profit": str(profit),
            "total_cost_turnover": str(self.turnover), "stake_principal_turnover": str(self.stake_turnover),
            "stake_fees": str(self.fees), "trade_count": len(self.trades), "open_positions": len(self.pending),
            "roi_percent": str(profit / self.turnover * 100) if self.turnover else None,
            "bankroll_return_percent": str(profit / self.config.bankroll * 100) if self.config.bankroll else None,
            "max_drawdown_percent": str(self.max_drawdown * 100),
            "peak_reserved_principal": str(self.peak_reserved), "rejected_allocations": self.rejected_allocations,
            "trades": self.trades, "equity_curve": self.curve,
        }


def roi_difference(fixed: dict, kelly: dict) -> dict:
    if fixed["roi_percent"] is None or kelly["roi_percent"] is None:
        return {"percentage_points": None, "relative_improvement_percent": None,
                "reason": "Both policies need nonzero turnover"}
    baseline, alternative = Decimal(fixed["roi_percent"]), Decimal(kelly["roi_percent"])
    return {
        "percentage_points": str(alternative - baseline),
        "relative_improvement_percent": str((alternative - baseline) / baseline * 100) if baseline > 0 else None,
        "reason": "Relative lift is undefined for a nonpositive baseline" if baseline <= 0 else None,
    }


def compare(snapshots: Iterable[Snapshot], results: dict[str, Settlement], config: ComparisonConfig) -> dict:
    with localcontext(Context(prec=50)):
        fixed = PaperLedger("fixed_fraction", config)
        kelly = PaperLedger("fractional_kelly", config)
        previous = None
        seen = {}
        candidate_frames = 0
        markets = 0
        for snapshot in snapshots:
            fingerprint = hashlib.sha256(snapshot.model_copy(update={
                "quotes": tuple(sorted(snapshot.quotes, key=lambda q: q.model_dump_json())),
            }).model_dump_json().encode()).hexdigest()
            if snapshot.snapshot_id in seen:
                if seen[snapshot.snapshot_id] != fingerprint:
                    raise ValueError("Replay snapshot ID reused with different content")
                continue
            if previous is not None and snapshot.captured_at < previous:
                raise ValueError("ROI replay snapshots must be chronological")
            if len({q.market.event_id for q in snapshot.quotes}) > 1:
                raise ValueError("ROI replay packets must contain one event at a time")
            seen[snapshot.snapshot_id] = fingerprint
            previous = snapshot.captured_at
            for ledger in (fixed, kelly):
                ledger.settle_through(previous, results)
            candidates = scan(snapshot, at=previous, max_age=timedelta(seconds=config.max_age_seconds))
            candidate_frames += bool(candidates)
            markets += len({q.market for q in snapshot.quotes})
            candidates = tuple(candidate for candidate in candidates if (
                len({leg.sportsbook_id for leg in candidate.legs}) >= 2
                and (candidate.market.event_id not in snapshot.events
                     or previous + timedelta(seconds=config.execution_delay_seconds)
                     < snapshot.events[candidate.market.event_id].commence_time)
            ))
            for ledger in (fixed, kelly):
                ledger.consider(candidates, previous, results)
        if results:
            end = max(result.settled_at for result in results.values())
            for ledger in (fixed, kelly):
                ledger.settle_through(end, results)
        summaries = {"fixed_fraction": fixed.summary(), "fractional_kelly": kelly.summary()}
        return {"schema_version": 1, "config": config.model_dump(mode="json"),
                "event_time_packets": len(seen), "market_snapshots_scanned": markets,
                "packets_with_candidates": candidate_frames, "policies": summaries,
                "roi_difference": roi_difference(summaries["fixed_fraction"], summaries["fractional_kelly"]),
                "assumptions": [
                    "Paper execution only; source prices do not establish accepted bets, real limits or achievable returns.",
                    "Both policies share quotes, fees, limits, positive modeled expected-profit gate and per-event seeded execution outcomes.",
                    "A successful execution fills all legs at the recorded price through the configured delay; failure loses the configured fraction of committed cost.",
                    "One position per event per policy, no repeated reinvestment in overlapping observations of the same event.",
                    "A comparison position uses at least two distinct traditional sportsbooks.",
                    "Cash pays principal and stake fees at entry. Equity carries pending principal at cost; fees are expensed immediately, with no mark-to-market valuation.",
                    "Principal remains locked until the supplied settlement event; a two-way moneyline tie refunds principal but not stake fees.",
                    "ROI denominator is cumulative committed cost including stake fees; bankroll return has a separate initial-capital denominator.",
                    "Relative ROI lift is undefined when baseline ROI is zero/negative or either policy has no turnover.",
                ]}
