"""Chronological, observation-time replay of an attributed static historical board."""

import argparse
import hashlib
import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
from pydantic import Field

from app.benchmark import source_hash
from app.detection import scan
from app.odds import eligible_quotes
from app.schemas import Contract, MarketKey, Quote, Snapshot
from app.staking import BookTerms, StakeRequest, allocate
from app.workloads import coverage

DATA = Path("data/historical/sharpapi/worldcup_2026_odds_snapshot.csv")
BOOKS = frozenset({
    "betrivers", "bovada", "caesars", "circa", "draftkings", "fanduel", "hardrock",
    "pinnacle", "skybet", "sportzino", "thescorebet",
})


class ReplayConfig(Contract):
    cadence_seconds: int = Field(default=60, gt=0)
    freshness_seconds: int = Field(default=120, ge=0)
    execution_delay_seconds: int = Field(default=1, ge=0)
    success_probability: Decimal = Field(default=Decimal("0.99"), ge=0, le=1)
    failure_loss_fraction: Decimal = Field(default=Decimal(1), ge=0, le=1)
    budget: Decimal = Field(default=Decimal(100), gt=0)
    terms: BookTerms = BookTerms(
        min_stake="1", max_stake="100", max_total_stake="100", stake_increment="0.01",
        commission_rate="0", stake_fee_rate="0.001",
    )


def load_board(path: Path) -> tuple[tuple[Quote, ...], dict, dict]:
    """Fail closed on ambiguous/duplicate traditional 1X2 groups, never pick best duplicates."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    moneyline = frame[frame.market_type == "moneyline"]
    selected = moneyline[
        moneyline.sportsbook.isin(BOOKS) & (moneyline.is_live == "False")
        & (moneyline.sport == "soccer") & (moneyline.line == "")
    ]
    quotes = []
    starts = {}
    excluded_groups = []
    for (event, book), group in selected.groupby(["event_id", "sportsbook"], sort=True):
        if len(group) != 3 or set(group.selection_type) != {"home", "away", "draw"}:
            excluded_groups.append({"event": event, "book": book, "reason": "not exactly one home/draw/away"})
            continue
        homes = {value.casefold() for value in group.home_team}
        aways = {value.casefold() for value in group.away_team}
        times = pd.to_datetime(group.event_start_time, utc=True, format="ISO8601")
        valid_selections = all(
            row.selection.casefold() in ({"draw", "tie", "x"} if row.selection_type == "draw"
                                        else homes if row.selection_type == "home" else aways)
            for row in group.itertuples()
        )
        if len(homes) != 1 or len(aways) != 1 or homes == aways or times.nunique() != 1 or not valid_selections:
            excluded_groups.append({"event": event, "book": book, "reason": "ambiguous identity/selection/start"})
            continue
        start = times.iloc[0].to_pydatetime()
        if event in starts and starts[event] != start:
            raise ValueError("Conflicting event start times")
        starts[event] = start
        market = MarketKey(
            event_id=event, market_type="moneyline", period="regulation",
            settlement_rules="assumed_regulation_1x2", outcome_ids=("home", "away", "draw"),
        )
        for row in group.itertuples():
            # Round observation UP to Python microseconds; never reveal a row early.
            observed = pd.Timestamp(row.timestamp).ceil("us").to_pydatetime()
            quotes.append(Quote(
                market=market, sportsbook_id=book, outcome_id=row.selection_type,
                decimal_odds=row.odds_decimal, source_price=row.odds_decimal,
                source_format="decimal", quoted_at=observed, observed_at=observed,
            ))
    if not quotes:
        raise ValueError("No compatible pregame sportsbook 1X2 quotes")
    return tuple(quotes), starts, {
        "input_rows": len(frame), "moneyline_rows": len(moneyline),
        "selected_rows_before_group_validation": len(selected), "accepted_rows": len(quotes),
        "excluded_rows": len(frame) - len(quotes), "excluded_groups": excluded_groups,
        "filters": "pregame soccer moneyline, blank line, explicit traditional-book allowlist; exact home/draw/away triples",
    }


def distribution(values) -> dict:
    series = pd.Series(list(values), dtype="float64")
    if series.empty:
        return {"count": 0, "min": None, "p50": None, "p95": None, "max": None}
    return {"count": len(series), "min": float(series.min()), "p50": float(series.quantile(0.5)),
            "p95": float(series.quantile(0.95)), "max": float(series.max())}


def replay(quotes: tuple[Quote, ...], starts: dict, config: ReplayConfig) -> dict:
    """Each row is available only from observed_at; no resampling/backfill of prices."""
    if not quotes:
        raise ValueError("Replay requires quotes")
    cadence = timedelta(seconds=config.cadence_seconds)
    freshness = timedelta(seconds=config.freshness_seconds)
    delay = timedelta(seconds=config.execution_delay_seconds)
    start = pd.Timestamp(min(q.observed_at for q in quotes)).floor(f"{config.cadence_seconds}s").to_pydatetime()
    end = (pd.Timestamp(max(q.observed_at for q in quotes) + freshness)
           .ceil(f"{config.cadence_seconds}s").to_pydatetime() + cadence)
    ordered = sorted(quotes, key=lambda q: (q.observed_at, q.market.model_dump_json(),
                                          q.sportsbook_id, q.outcome_id))
    current = {}
    cursor = 0
    episodes = []
    active = {}
    observations = []
    scans = []
    at = start
    while at <= end:
        while cursor < len(ordered) and ordered[cursor].observed_at <= at:
            quote = ordered[cursor]
            key = (quote.market, quote.sportsbook_id, quote.outcome_id)
            previous = current.get(key)
            if previous and previous.observed_at == quote.observed_at:
                raise ValueError("Duplicate observation identity/time")
            current[key] = quote
            cursor += 1
        available = tuple(q for q in current.values() if starts[q.market.event_id] > at)
        snapshot = Snapshot(schema_version=1, snapshot_id=f"history-{at.isoformat()}",
                            captured_at=at, quotes=available)
        candidates = scan(snapshot, at=at, max_age=freshness)
        fresh = eligible_quotes(available, at=at, max_age=freshness)
        scans.append({"at": at.isoformat(), "fresh_quotes": len(fresh),
                      "coverage": coverage(snapshot.model_copy(update={"quotes": fresh})),
                      "raw_detections": len(candidates)})
        present = set()
        for candidate in candidates:
            identity = (candidate.market, tuple(leg.sportsbook_id for leg in candidate.legs))
            present.add(identity)
            if identity not in active:
                active[identity] = len(episodes)
                episodes.append({
                    "id": len(episodes), "market": candidate.market.model_dump(mode="json"),
                    "books_in_outcome_order": list(identity[1]), "first_at": at.isoformat(),
                    "last_at": at.isoformat(), "observations": 0, "modeled_feasible": False,
                    "sampled_model_span_seconds": 0, "end_reason": "end_of_dataset",
                    "actual_quote_lifetime_known": False,
                })
            episode = episodes[active[identity]]
            episode["last_at"] = at.isoformat()
            episode["observations"] += 1
            episode["sampled_model_span_seconds"] = (episode["observations"] - 1) * config.cadence_seconds
            request = StakeRequest(budget=config.budget,
                                   books={leg.sportsbook_id: config.terms for leg in candidate.legs})
            plan = allocate(candidate, request)
            expected_profit = (config.success_probability * plan.worst_profit
                               - (1 - config.success_probability) * config.failure_loss_fraction * plan.total_cost)
            survives_delay = (starts[candidate.market.event_id] > at + delay
                              and all(at + delay - leg.quoted_at <= freshness for leg in candidate.legs))
            feasible = plan.status == "actionable" and survives_delay and expected_profit > 0
            episode["modeled_feasible"] |= feasible
            observations.append({
                "at": at.isoformat(), "episode_id": episode["id"],
                "leg_observed_at": [leg.observed_at.isoformat() for leg in candidate.legs],
                "theoretical_return_percent": str(candidate.theoretical_return * 100),
                "implied_sum": str(candidate.implied_sum), "stake_status": plan.status,
                "modeled_feasible": feasible, "fresh_through_assumed_delay": survives_delay,
                "stakes": list(map(str, plan.stakes)), "total_cost": str(plan.total_cost),
                "worst_profit": str(plan.worst_profit), "binary_expected_profit": str(expected_profit),
            })
        for identity in list(active):
            if identity not in present:
                episode = episodes[active.pop(identity)]
                episode["first_absent_scan_at"] = at.isoformat()
                episode["end_reason"] = "modeled_expiry_or_changed_observation_or_event_start"
        at += cadence
    full = Snapshot(schema_version=1, snapshot_id="accepted-history", captured_at=end, quotes=quotes)
    return {
        "config": config.model_dump(mode="json"), "pandas": pd.__version__,
        "scan_start": start.isoformat(), "scan_end": end.isoformat(),
        "accepted_source_coverage": coverage(full), "scan_count": len(scans),
        "raw_detections": len(observations), "unique_episodes": len(episodes),
        "modeled_feasible_episodes": sum(e["modeled_feasible"] for e in episodes),
        "modeled_feasible_observations": sum(o["modeled_feasible"] for o in observations),
        "sampled_model_span_seconds": distribution(e["sampled_model_span_seconds"] for e in episodes),
        "theoretical_return_percent": distribution(float(o["theoretical_return_percent"]) for o in observations),
        "stake_status_counts": dict(Counter(o["stake_status"] for o in observations)),
        "episodes": episodes, "observations": observations, "scans": scans,
        "assumptions": [
            "Static board: one capture per source, no recurring source sampling cadence or price-change history.",
            "Capture timestamp is observation availability; quote update time unavailable, assigned capture time for modeled freshness.",
            "Explicit sportsbook home/draw/away triples assumed regulation 1X2; source settlement rules not independently verified.",
            "Carry observed prices forward for configured freshness only; no evidence prices persisted or bets were accepted.",
            "One-second execution delay assumes unchanged prices; binary success/failure probabilities and book terms are illustrative.",
            "Each book assignment is evaluated independently with its own budget; episodes overlap and profits must not be summed into portfolio returns.",
            "Sampled model spans are last-minus-first active scan, not measured real opportunity durations; all actual lifetimes are censored/unknown.",
            "No realized returns, bankroll trajectory or win/loss outcomes are inferred from this dataset.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DATA)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    provenance = json.loads((args.input.parent / "provenance.json").read_text())
    if hashlib.sha256(args.input.read_bytes()).hexdigest() != provenance["sha256"]:
        raise ValueError("Historical input hash does not match provenance")
    config = ReplayConfig.model_validate_json(args.config.read_text()) if args.config else ReplayConfig()
    quotes, starts, selection = load_board(args.input)
    result = {"schema_version": 1, "provenance": provenance,
              "python_source_and_lock_sha256": source_hash(), "selection": selection,
              **replay(quotes, starts, config)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("raw_detections", "unique_episodes", "modeled_feasible_episodes")}))


if __name__ == "__main__":
    main()
