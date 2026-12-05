"""Attribute archived losses and enumerate exact execution paths on sparse replays."""

import argparse
import json
from decimal import Context, Decimal, localcontext
from functools import partial
from pathlib import Path

from app.entry_selection import EntryControls, run_policy
from app.mlb_experiment import split_cohorts
from app.mlb_history import ROOT, protocol
from app.roi import ComparisonConfig, PaperLedger, Settlement


class UndecidedExecution(Exception):
    def __init__(self, event):
        self.event = event


class ScenarioLedger(PaperLedger):
    def __init__(self, *args, outcomes, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = outcomes

    def execution_succeeds(self, event):
        if event not in self.outcomes:
            raise UndecidedExecution(event)
        return self.outcomes[event]


def exact_execution(records, results, config, *, mode="fractional_kelly", maximum_paths=4096,
                    ledger_type=ScenarioLedger):
    """Branch at actual traded events, rerunning allocation under each cash history."""
    if maximum_paths < 1:
        raise ValueError("At least one execution path is required")
    with localcontext(Context(prec=50)):
        queue = [({}, Decimal(1))]
        paths = []
        p = config.execution.success_probability
        while queue:
            outcomes, probability = queue.pop()
            try:
                run = run_policy(records, results, config, EntryControls(), mode=mode,
                                 ledger_factory=partial(ledger_type, outcomes=outcomes))
            except UndecidedExecution as branch:
                for success, chance in ((False, 1 - p), (True, p)):
                    if chance:
                        queue.append(({**outcomes, branch.event: success}, probability * chance))
                if len(queue) + len(paths) > maximum_paths:
                    raise ValueError("Exact execution tree exceeds the explicit path limit") from None
            else:
                paths.append({"probability": str(probability), "outcomes": outcomes, "run": run})
        mass = sum((Decimal(path["probability"]) for path in paths), Decimal(0))
        if mass != 1:
            raise ValueError("Execution path probabilities must sum to one")
        def expectation(key):
            return sum((Decimal(path["probability"]) * Decimal(path["run"][key]) for path in paths), Decimal(0))
        profit, turnover = expectation("profit"), expectation("total_cost_turnover")
        undefined = sum((Decimal(path["probability"]) for path in paths if path["run"]["roi_percent"] is None), Decimal(0))
        return {
            "path_count": len(paths), "probability_mass": str(mass), "expected_profit": str(profit),
            "expected_cost_turnover": str(turnover),
            "roi_on_expected_totals_percent": str(profit / turnover * 100) if turnover else None,
            "expected_path_roi_percent": str(expectation("roi_percent")) if not undefined else None,
            "no_turnover_probability": str(undefined),
            "loss_probability": str(sum((Decimal(path["probability"]) for path in paths if Decimal(path["run"]["profit"]) < 0), Decimal(0))),
            "paths": paths,
            "warning": "Exact expectation under the assumed independent 99%-fill/full-cost-loss model; not observed profit, empirical fill probability or a strategy improvement.",
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/milestone-9/loss-diagnosis.json"))
    args = parser.parse_args()
    bundle = json.loads((ROOT / "evaluation-input.json").read_text())
    config = ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text())
    cohorts = split_cohorts(bundle["records"], {key: Settlement.model_validate(value) for key, value in bundle["settlements"].items()}, protocol())
    cohort = cohorts["test"]
    original = json.loads(Path("artifacts/milestone-8/roi-comparison.json").read_text())
    baseline = original["test"]["baseline_kelly"]
    failure_runs = []
    for run in baseline["runs"]:
        failures = [trade for trade in run["trades"] if not trade["execution_success"]]
        failure_runs.append({"seed": run["seed"], "trade_count": run["trade_count"], "profit": run["profit"],
                             "roi_percent": run["roi_percent"], "failure_count": len(failures),
                             "failure_cost": str(sum((Decimal(trade["cost"]) for trade in failures), Decimal(0)))})
    output = {"schema_version": 1, "frozen_test_seed_attribution": failure_runs,
              "exact_execution": {mode: exact_execution(cohort["records"], cohort["results"], config, mode=mode)
                                  for mode in ("fixed_fraction", "fractional_kelly")},
              "frozen_result_preserved": "Milestone 8's five-seed mean is unchanged. Exact model expectation answers a different question and is not substituted for it."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({mode: {key: value for key, value in report.items() if key != "paths"}
                      for mode, report in output["exact_execution"].items()}))


if __name__ == "__main__":
    main()
