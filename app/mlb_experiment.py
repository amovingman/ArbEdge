"""Development-only entry selection, validation lock and untouched MLB paper test."""

import argparse
import hashlib
import json
import platform
import subprocess
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import numpy as np

from app import entry_selection, mlb_cache, mlb_history, roi
from app.entry_selection import EntryControls, aggregate, choose_on_development, run_policy
from app.mlb_history import ROOT
from app.roi import ComparisonConfig, Settlement, roi_difference


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_label(path: Path) -> str:
    """Keep report provenance useful without publishing the machine's directory tree."""
    try:
        return path.resolve().relative_to(Path(__file__).resolve().parent.parent).as_posix()
    except ValueError:
        return path.name


def split_cohorts(records: list[dict], results: dict[str, Settlement], settings: dict) -> dict:
    development_end = datetime.fromisoformat(settings["development_end"])
    validation_end = datetime.fromisoformat(settings["validation_end"])
    cohorts = {name: {"records": [], "results": {}, "excluded_boundary_frames": 0}
               for name in ("development", "validation", "test")}
    for event, result in results.items():
        name = ("development" if result.commence_time < development_end else
                "validation" if result.commence_time < validation_end else "test")
        cohorts[name]["results"][event] = result
    for record in records:
        event, at = record["event_id"], datetime.fromisoformat(record["at"])
        if event not in results:
            raise ValueError("Unmatched candidate event")
        name = next(name for name, cohort in cohorts.items() if event in cohort["results"])
        time_name = "development" if at < development_end else "validation" if at < validation_end else "test"
        if name != time_name:
            cohorts[name]["excluded_boundary_frames"] += 1
        else:
            cohorts[name]["records"].append(record)
    return cohorts


def paired_uncertainty(baseline: list[dict], alternative: list[dict], events: list[str],
                       repetitions: int, seed: int) -> dict:
    if len(baseline) != len(alternative) or any(a["seed"] != b["seed"] for a, b in zip(baseline, alternative)):
        raise ValueError("Bootstrap requires paired execution seeds")
    values = np.zeros((len(baseline), len(events), 4))
    indices = {event: index for index, event in enumerate(events)}
    traded = set()
    for seed_index, pair in enumerate(zip(baseline, alternative)):
        for offset, run in zip((0, 2), pair):
            for trade in run["trades"]:
                values[seed_index, indices[trade["event_id"]], offset:offset + 2] += [float(trade["profit"]), float(trade["cost"])]
                traded.add(trade["event_id"])
    rng = np.random.default_rng(seed)
    differences = []
    for _ in range(repetitions):
        if not events or not baseline:
            break
        # One common execution scenario per replicate, paired event resampling.
        sample = values[rng.integers(len(baseline)), rng.integers(len(events), size=len(events))].sum(axis=0)
        if sample[1] > 0 and sample[3] > 0:
            differences.append(float((sample[2] / sample[3] - sample[0] / sample[1]) * 100))
    return {
        "event_count": len(events), "traded_event_count": len(traded),
        "execution_seeds": [run["seed"] for run in baseline], "repetitions": repetitions,
        "valid_replicates": len(differences), "undefined_replicates": repetitions - len(differences),
        "roi_difference_percentage_points_95_interval": list(map(float, np.quantile(differences, [0.025, 0.975]))) if differences else None,
        "method": "Paired event bootstrap including zero-trade games, with one common modeled execution seed per replicate.",
        "limitation": "Conditional on these recorded games, prices and assumed fills; does not estimate actual execution risk or rerun capital allocation in bootstrap portfolios.",
    }


def passes_validation(selection: dict, baseline: dict, proposed: dict, interval: dict,
                      settings: dict, plan: dict) -> tuple[bool, list[str]]:
    reasons = []
    if not selection["promotable"]:
        reasons.append("No eligible development variant")
    if proposed["minimum_trade_count"] < plan["minimum_validation_trades"]:
        reasons.append("Insufficient validation trades")
    if proposed["minimum_trade_count"] < baseline["maximum_trade_count"] * Decimal(settings["minimum_retained_trade_fraction"]):
        reasons.append("Insufficient validation retention")
    if (baseline["mean_roi_percent"] is None or proposed["mean_roi_percent"] is None
            or Decimal(proposed["mean_roi_percent"]) <= Decimal(baseline["mean_roi_percent"])):
        reasons.append("No higher mean validation ROI")
    bounds = interval["roi_difference_percentage_points_95_interval"]
    if bounds is None or bounds[0] <= 0:
        reasons.append("Validation interval does not exclude zero improvement")
    if interval["valid_replicates"] < settings["bootstrap_repetitions"] * Decimal(plan["minimum_valid_bootstrap_fraction"]):
        reasons.append("Too many undefined bootstrap replicates")
    return not reasons, reasons


def evaluate(records: list[dict], results: dict[str, Settlement], config: ComparisonConfig,
             settings: dict, plan: dict) -> dict:
    cohorts = split_cohorts(records, results, settings)

    def run(name, controls, seeds, mode="fractional_kelly"):
        cohort = cohorts[name]
        runs = [run_policy(cohort["records"], cohort["results"],
                           config.model_copy(update={"seed": seed}), controls, mode=mode) for seed in seeds]
        return {"controls": controls.model_dump(mode="json"), "summary": aggregate(runs), "runs": runs}

    neutral = EntryControls()
    development_baseline = run("development", neutral, settings["development_seeds"])
    variants = [run("development", EntryControls(minimum_net_return=floor, confirmation_ticks=ticks),
                    settings["development_seeds"])
                for floor in settings["net_return_floors"] for ticks in settings["confirmation_ticks"]]
    selection = choose_on_development(variants, development_baseline["summary"],
                                      minimum_trades=settings["minimum_development_trades"],
                                      retained_fraction=Decimal(settings["minimum_retained_trade_fraction"]))
    proposed = EntryControls.model_validate(selection["controls"])
    validation_baseline = run("validation", neutral, settings["development_seeds"])
    validation_proposed = run("validation", proposed, settings["development_seeds"])
    uncertainty = paired_uncertainty(validation_baseline["runs"], validation_proposed["runs"],
                                     sorted(cohorts["validation"]["results"]), settings["bootstrap_repetitions"],
                                     plan["bootstrap_seed"])
    accepted, reasons = passes_validation(selection, validation_baseline["summary"], validation_proposed["summary"],
                                          uncertainty, settings, plan)
    locked = proposed if accepted else neutral
    lock = {"controls": locked.model_dump(mode="json"), "promoted": accepted,
            "validation_rejections": reasons, "development_selection": selection}
    lock_digest = hashlib.sha256(json.dumps(lock, sort_keys=True).encode()).hexdigest()
    # The test period is first evaluated only after the selection lock above.
    test_baseline = run("test", neutral, settings["test_seeds"])
    test_selected = run("test", locked, settings["test_seeds"])
    test_fixed = run("test", neutral, settings["test_seeds"], mode="fixed_fraction")
    test_difference = roi_difference(
        {"roi_percent": test_baseline["summary"]["mean_roi_percent"]},
        {"roi_percent": test_selected["summary"]["mean_roi_percent"]})
    return {
        "schema_version": 1, "protocol": settings, "experiment_plan": plan,
        "comparison_config": config.model_dump(mode="json"),
        "cohorts": {name: {"matched_games": len(cohort["results"]),
                            "candidate_event_frames": len(cohort["records"]),
                            "candidate_events": len({record["event_id"] for record in cohort["records"]}),
                            "excluded_boundary_frames": cohort["excluded_boundary_frames"]}
                    for name, cohort in cohorts.items()},
        "development": {"baseline": development_baseline, "all_variants": variants},
        "validation": {"baseline": validation_baseline, "proposed": validation_proposed, "uncertainty": uncertainty},
        "selection_lock": lock, "selection_lock_sha256": lock_digest,
        "test": {"fixed_fraction": test_fixed, "baseline_kelly": test_baseline, "selected_kelly": test_selected,
                 "roi_difference": test_difference,
                 "uncertainty": paired_uncertainty(test_baseline["runs"], test_selected["runs"],
                                                   sorted(cohorts["test"]["results"]), settings["bootstrap_repetitions"],
                                                   plan["bootstrap_seed"])},
        "conclusion": "Controls passed development and validation; assess the untouched test interval before making an improvement claim." if accepted else
                      "No variant passed the frozen selection requirements. Retained baseline; no reliable ROI improvement established.",
        "limitations": [
            "Paper returns only. Prices and modeled complete fills do not establish accepted bets, available liquidity, actual limits or real profits.",
            "A reported 99% complete-fill probability and full-cost failure loss are assumptions, not fitted execution observations.",
            "Matched games without tradable entries contribute zero trades. ROI is profit divided by committed cost turnover; bankroll return is a separate measure.",
            "Snapshots and raw ticks are not independent bets. One position per game; principal remains reserved until modeled grading.",
            "A new source and period change the opportunity mix; cross-dataset ROI differences do not measure a strategy improvement.",
        ],
    }


def verified_inputs(cache: Path, opportunities: Path) -> tuple[list[dict], dict, dict]:
    preparation = mlb_history.load_preparation(cache)
    metadata = json.loads(opportunities.with_suffix(".meta.json").read_text())
    expected = {
        "preparation_sha256": digest(cache / "preparation.json"),
        "protocol_sha256": digest(ROOT / "selection-protocol.json"),
        "replay_source_sha256": digest(Path(mlb_history.__file__)),
        "cache_builder_sha256": digest(Path(mlb_cache.__file__)),
    }
    if any(metadata[key] != value for key, value in expected.items()):
        raise ValueError("Opportunity cache provenance differs; rebuild before evaluating")
    data = list(mlb_cache.records(opportunities))
    settings = mlb_history.protocol()
    if any(record["slot"] != int(datetime.fromisoformat(record["at"]).timestamp()) // settings["replay_step_seconds"] for record in data):
        raise ValueError("Opportunity slot differs from original replay clock")
    return data, preparation, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "cache")
    parser.add_argument("--opportunities", type=Path, default=ROOT / "cache/opportunities.jsonl.gz")
    parser.add_argument("--output", type=Path, default=Path("artifacts/milestone-8/roi-comparison.json"))
    args = parser.parse_args()
    data, preparation, metadata = verified_inputs(args.cache, args.opportunities)
    config = ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text())
    settings = mlb_history.protocol()
    if config.max_age_seconds != settings["freshness_seconds"] or config.execution_delay_seconds != settings["execution_delay_seconds"]:
        raise ValueError("Replay and execution clocks must match the frozen protocol")
    output = evaluate(data, mlb_history.settlements(preparation), config, settings,
                      json.loads((ROOT / "experiment-plan.json").read_text()))
    output["provenance"] = {
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "python": platform.python_version(), "audit": metadata,
        "file_sha256": {source_label(path): digest(path) for path in (
            ROOT / "manifest.json", ROOT / "selection-protocol.json", ROOT / "comparison-config.json",
            ROOT / "experiment-plan.json", Path(__file__), Path(entry_selection.__file__), Path(roi.__file__))},
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"conclusion": output["conclusion"], "cohorts": output["cohorts"],
                      "test": {key: value["summary"] for key, value in output["test"].items() if "summary" in value}}))


if __name__ == "__main__":
    main()
