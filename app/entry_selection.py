"""Causal entry controls and development-only selection for the wider replay."""

from datetime import datetime
from decimal import Context, Decimal, localcontext

from pydantic import Field

from app.candidates import Candidate
from app.roi import ComparisonConfig, PaperLedger, Settlement
from app.schemas import Contract
from app.staking import Rate


class EntryControls(Contract):
    minimum_net_return: Rate = Decimal(0)
    confirmation_ticks: int = Field(default=1, ge=1, le=10)


def signature(candidate: Candidate) -> tuple:
    return (candidate.market, tuple((leg.sportsbook_id, leg.decimal_odds) for leg in candidate.legs))


class Confirmations:
    def __init__(self, required: int):
        if not 1 <= required <= 10:
            raise ValueError("Confirmation count must be between one and ten")
        self.required = required
        self.history = {}

    def observe(self, candidates: tuple[Candidate, ...], slot: int) -> tuple[Candidate, ...]:
        accepted = []
        for candidate in candidates:
            key = signature(candidate)
            previous, count = self.history.get(key, (None, 0))
            if previous == slot:
                continue  # Duplicate assignments cannot add a confirmation.
            count = count + 1 if previous == slot - 1 else 1
            self.history[key] = (slot, count)
            if count >= self.required:
                accepted.append(candidate)
        return tuple(accepted)


def run_policy(records: list[dict], results: dict[str, Settlement], config: ComparisonConfig,
               controls: EntryControls, *, mode="fractional_kelly", ledger_factory=PaperLedger) -> dict:
    with localcontext(Context(prec=50)):
        ledger = ledger_factory(mode, config, minimum_net_return=controls.minimum_net_return)
        confirmation = Confirmations(controls.confirmation_ticks)
        previous = None
        for record in records:
            at = datetime.fromisoformat(record["at"])
            key = (at, record["event_id"])
            if previous is not None and key <= previous:
                raise ValueError("Entry replay records must be unique and chronological")
            previous = key
            if record["event_id"] not in results:
                raise ValueError("Entry replay event has no validated settlement")
            ledger.settle_through(at, results)
            candidates = tuple(Candidate.model_validate(value) for value in record["candidates"])
            if any(candidate.market.event_id != record["event_id"] for candidate in candidates):
                raise ValueError("Candidate event does not match replay record")
            candidates = tuple(candidate for candidate in candidates if all(
                leg.observed_at <= at and leg.quoted_at <= at for leg in candidate.legs
            ) and len({leg.sportsbook_id for leg in candidate.legs}) >= 2)
            ledger.consider(confirmation.observe(candidates, record["slot"]), at, results)
        if results:
            ledger.settle_through(max(value.settled_at for value in results.values()), results)
        return {**ledger.summary(), "controls": controls.model_dump(mode="json"), "seed": config.seed}


def aggregate(runs: list[dict]) -> dict:
    values = [Decimal(run["roi_percent"]) for run in runs if run["roi_percent"] is not None]
    return {
        "mean_roi_percent": str(sum(values) / len(values)) if len(values) == len(runs) and values else None,
        "minimum_trade_count": min((run["trade_count"] for run in runs), default=0),
        "maximum_trade_count": max((run["trade_count"] for run in runs), default=0),
        "mean_profit": str(sum(Decimal(run["profit"]) for run in runs) / len(runs)) if runs else "0",
        "mean_turnover": str(sum(Decimal(run["total_cost_turnover"]) for run in runs) / len(runs)) if runs else "0",
        "worst_drawdown_percent": str(max((Decimal(run["max_drawdown_percent"]) for run in runs), default=Decimal(0))),
        "seed_count": len(runs),
    }


def choose_on_development(variants: list[dict], baseline: dict, *, minimum_trades: int,
                          retained_fraction: Decimal) -> dict:
    candidates = []
    diagnostics = []
    for value in variants:
        summary = value["summary"]
        reasons = []
        if summary["minimum_trade_count"] < minimum_trades:
            reasons.append("Insufficient development trades")
        if summary["minimum_trade_count"] < baseline["maximum_trade_count"] * retained_fraction:
            reasons.append("Insufficient retained trade coverage")
        if (summary["mean_roi_percent"] is None or baseline["mean_roi_percent"] is None
                or Decimal(summary["mean_roi_percent"]) <= Decimal(baseline["mean_roi_percent"])):
            reasons.append("No higher mean development ROI")
        diagnostics.append({"controls": value["controls"], "eligible": not reasons, "reasons": reasons})
        if not reasons:
            candidates.append(value)
    if not candidates:
        return {"controls": EntryControls().model_dump(mode="json"), "promotable": False,
                "reason": "No development variant met the frozen sample/retention/ROI requirements",
                "diagnostics": diagnostics}
    best = min(candidates, key=lambda value: (
        -Decimal(value["summary"]["mean_roi_percent"]),
        Decimal(value["controls"]["minimum_net_return"]), value["controls"]["confirmation_ticks"],
    ))
    return {"controls": best["controls"], "promotable": True,
            "reason": "Highest eligible development mean ROI; validation cannot retune controls",
            "diagnostics": diagnostics}
