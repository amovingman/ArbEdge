"""Run a frozen chronological paper comparison on the pinned free archive."""

import argparse
import hashlib
import json
import sys
from datetime import timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import AwareDatetime, Field

from app.history_data import ROOT, manifest, read_prices, read_results
from app.odds import normalize_price
from app.roi import ComparisonConfig, Settlement, compare
from app.schemas import Contract, EventInfo, MarketKey, Quote, Snapshot

PROTOCOL = ROOT / "comparison-protocol.json"


class ResearchProtocol(Contract):
    schema_version: Literal[1] = 1
    evaluation_split_at: AwareDatetime
    settlement_delay_seconds: int = Field(gt=0)
    bootstrap_repetitions: int = Field(ge=0)
    comparison: ComparisonConfig


def qualify_scores(prices: pd.DataFrame, results: dict) -> pd.DataFrame:
    identities = pd.DataFrame([
        {"game_id": game, "home": record["home"], "away": record["away"],
         "_actual_start": pd.Timestamp(record["commence_time"])} for game, record in results.items()
    ], columns=["game_id", "home", "away", "_actual_start"])
    if identities.empty:
        return prices.iloc[:0].copy()
    joined = prices.merge(identities, on=["game_id", "home", "away"], how="inner", validate="many_to_one")
    return joined[joined.snapshot_ts < joined._actual_start].drop(columns="_actual_start")


@lru_cache(maxsize=8192)
def _market(event, kind, line, soccer):
    return MarketKey(
        event_id=event, market_type="moneyline" if kind == "ml" else "total",
        period="regulation" if soccer else "full_game",
        settlement_rules="assumed_regulation" if soccer else "assumed_full_game_including_overtime",
        line=None if kind == "ml" else Decimal(str(line)),
        outcome_ids=("home", "away", "draw") if soccer and kind == "ml" else
                    ("home", "away") if kind == "ml" else ("over", "under"),
    )


@lru_cache(maxsize=8192)
def _price(american: int):
    return normalize_price(str(american), "american")


def packets(prices: pd.DataFrame, *, progress: bool = False):
    # These are the only fields available to strategy construction. No closing labels/features.
    columns = ["snapshot_ts", "game_id", "home", "away", "commence_time", "sport",
               "market", "line", "book", "side", "american_odds"]
    data = prices[columns].sort_values(["snapshot_ts", "game_id", "market", "line", "book", "side"], na_position="first")
    for i, ((at, event), frame) in enumerate(data.groupby(["snapshot_ts", "game_id"], sort=True)):
        quotes = []
        for row in frame.itertuples(index=False):
            market = _market(event, row.market, None if row.market == "ml" else row.line,
                             row.sport.startswith("soccer_"))
            quotes.append(Quote(
                market=market, sportsbook_id=row.book, outcome_id=row.side,
                source_price=str(int(row.american_odds)), source_format="american",
                decimal_odds=_price(int(row.american_odds)),
                quoted_at=at.to_pydatetime(), observed_at=at.to_pydatetime(),
            ))
        first = frame.iloc[0]
        yield Snapshot(
            schema_version=1, snapshot_id="oddsgap-" + hashlib.sha256(f"{event}:{at.isoformat()}".encode()).hexdigest(),
            captured_at=at.to_pydatetime(), quotes=tuple(quotes),
            events={event: EventInfo(home_team=first.home, away_team=first.away,
                                     commence_time=frame.commence_time.min().to_pydatetime())},
        )
        if progress and i and i % 1000 == 0:
            print(f"Replayed {i} original event-time packets", file=sys.stderr, flush=True)


def paired_interval(output: dict, events: list[str], repetitions: int, seed: int) -> dict:
    if not events or not repetitions:
        return {"roi_difference_percentage_points_95_interval": None, "valid_replicates": 0,
                "reason": "No events or bootstrap disabled"}
    values = np.zeros((len(events), 4))
    indices = {event: i for i, event in enumerate(events)}
    traded = set()
    for offset, mode in ((0, "fixed_fraction"), (2, "fractional_kelly")):
        for trade in output["policies"][mode]["trades"]:
            values[indices[trade["event_id"]], offset:offset + 2] = [float(trade["profit"]), float(trade["cost"])]
            traded.add(trade["event_id"])
    rng = np.random.default_rng(seed)
    resampled = values[rng.integers(0, len(events), size=(repetitions, len(events)))].sum(axis=1)
    valid = (resampled[:, 1] > 0) & (resampled[:, 3] > 0)
    differences = (resampled[valid, 2] / resampled[valid, 3] - resampled[valid, 0] / resampled[valid, 1]) * 100
    return {
        "event_count": len(events), "traded_event_count": len(traded), "repetitions": repetitions,
        "valid_replicates": int(valid.sum()), "zero_turnover_replicates": int((~valid).sum()),
        "roi_difference_percentage_points_95_interval": list(map(float, np.quantile(differences, [0.025, 0.975]))) if len(differences) else None,
        "method": "Paired nonparametric bootstrap by event, including zero-trade events; not by quote or snapshot.",
        "limitation": "Conditional on this one-week sample, fixed scenario/seed and modeled fills; not uncertainty about real execution or guaranteed performance.",
    }


def evaluate(prices: pd.DataFrame, results: dict, protocol: ResearchProtocol, *, progress=False, sensitivities=True) -> dict:
    matched = qualify_scores(prices, results)
    split = pd.Timestamp(protocol.evaluation_split_at)
    game_starts = {event: pd.Timestamp(row["commence_time"]) for event, row in results.items()}
    early = {event for event, start in game_starts.items() if start < split}
    cohorts = {
        "early_period": matched[matched.game_id.isin(early) & (matched.snapshot_ts < split)],
        "later_holdout": matched[~matched.game_id.isin(early) & (matched.snapshot_ts >= split)],
    }
    scenarios = {"primary": protocol.comparison}
    if sensitivities:
        for name, probability in (("complete_execution", "1"), ("execution_95_percent", "0.95")):
            execution = protocol.comparison.execution.model_copy(update={"success_probability": Decimal(probability)})
            scenarios[name] = protocol.comparison.model_copy(update={"execution": execution})
    outputs = {}
    for name, config in scenarios.items():
        outputs[name] = {}
        for period, frame in cohorts.items():
            events = sorted(frame.game_id.unique())
            settlements = {event: Settlement(
                event_id=event, commence_time=game_starts[event].to_pydatetime(),
                settled_at=(game_starts[event] + timedelta(seconds=protocol.settlement_delay_seconds)).to_pydatetime(),
                home_score=results[event]["home_score"], away_score=results[event]["away_score"],
            ) for event in events}
            if progress:
                print(f"Evaluating {name}/{period}: {len(events)} score-qualified events", file=sys.stderr, flush=True)
            output = compare(packets(frame, progress=progress), settlements, config)
            output["cohort"] = {"events": len(events), "quote_rows": len(frame),
                                "first_capture": frame.snapshot_ts.min().isoformat() if len(frame) else None,
                                "last_capture": frame.snapshot_ts.max().isoformat() if len(frame) else None}
            output["paired_uncertainty"] = paired_interval(output, events, protocol.bootstrap_repetitions, config.seed)
            outputs[name][period] = output
            if progress:
                print(f"Finished {name}/{period}: {output['roi_difference']}", file=sys.stderr, flush=True)
    return {
        "schema_version": 1, "protocol": protocol.model_dump(mode="json"), "scenarios": outputs,
        "settlement_time_assumption": "Actual grading times are absent. Scores are released only at final scheduled start plus the fixed modeled delay; no bankroll is released at kickoff.",
        "evaluation_split": "Early events start before the cutoff. Later holdout events start after it and use only captures at/after cutoff. Parameters are not fitted on either cohort.",
        "exclusions": "Only exact game/team score joins, valid pregame captures, complete traditional-book boards and moneyline/half-point totals. Missing results are excluded, never guessed.",
        "label_warning": "Paper ROI on a score-qualified subset, not realized returns across the whole 64,273-snapshot archive. No target percentage is imposed.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "raw")
    parser.add_argument("--protocol", type=Path, default=PROTOCOL)
    parser.add_argument("--output", type=Path, default=Path("artifacts/milestone-7/roi-comparison.json"))
    args = parser.parse_args()
    protocol = ResearchProtocol.model_validate_json(args.protocol.read_text())
    prices, selection = read_prices(args.directory)
    results = read_results(args.directory)
    output = evaluate(prices, results, protocol, progress=True)
    output.update(provenance=manifest(), input_selection=selection,
                  protocol_sha256=hashlib.sha256(args.protocol.read_bytes()).hexdigest())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({name: {period: value["roi_difference"] for period, value in cohorts.items()}
                      for name, cohorts in output["scenarios"].items()}))


if __name__ == "__main__":
    main()
