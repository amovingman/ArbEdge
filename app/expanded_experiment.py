"""Compare unchanged risk assumptions on a frozen, broader retrospective replay."""

import argparse
import gzip
import json
import subprocess
from functools import partial
from pathlib import Path

from app import bankroll, expanded_history, roi
from app.entry_selection import EntryControls, aggregate, run_policy
from app.expanded_history import BUNDLE, PLAN, settings
from app.mlb_experiment import digest, paired_uncertainty, source_label
from app.mlb_history import ROOT
from app.roi import ComparisonConfig, PaperLedger, Settlement, roi_difference


def evaluate(bundle, config, plan, *, progress=False):
    results = {event: Settlement.model_validate(value) for event, value in bundle["settlements"].items()}
    policies = {}
    for name, mode, refinements in (("legacy_kelly", "fractional_kelly", 0),
                                    ("refined_kelly", "fractional_kelly", plan["allocation_refinements"]),
                                    ("fixed_fraction", "fixed_fraction", 0)):
        runs = []
        for seed in plan["seeds"]:
            runs.append(run_policy(bundle["records"], results, config.model_copy(update={"seed": seed}),
                                   EntryControls(), mode=mode,
                                   ledger_factory=partial(PaperLedger, allocation_refinements=refinements)))
            if progress and len(runs) % 20 == 0:
                print(f"{name}: completed {len(runs)}/{len(plan['seeds'])} seeds", flush=True)
        policies[name] = {"summary": aggregate(runs),
                          "original_five_seeds": aggregate([run for run in runs if run["seed"] in plan["original_seeds"]]),
                          "runs": runs}
    baseline, refined = policies["legacy_kelly"], policies["refined_kelly"]
    return {"schema_version": 1, "protocol": plan, "config": config.model_dump(mode="json"),
            "audit": bundle["audit"], "policies": policies,
            "roi_difference": roi_difference({"roi_percent": baseline["summary"]["mean_roi_percent"]},
                                              {"roi_percent": refined["summary"]["mean_roi_percent"]}),
            "uncertainty": paired_uncertainty(baseline["runs"], refined["runs"], sorted(results),
                                               plan["bootstrap_repetitions"], plan["bootstrap_seed"]),
            "warnings": ["Retrospective evaluation on games already inspected; not independent confirmation or realized profit.",
                         "105 deterministic execution seeds are simulated scenarios, not 105 separate historical datasets.",
                         "Do not compare a new whole-period/window ROI against the old 204-game last-hour test as a controlled strategy lift.",
                         "Both Kelly variants use identical earlier quotes, fees, execution outcomes, failure severity and limits. Only refinement differs.",
                         "A positive number under assumed fills does not measure live executable ROI; default policy stays unchanged."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/milestone-9/expanded-comparison.json.gz"))
    args = parser.parse_args()
    plan = settings()
    with gzip.open(BUNDLE, "rt") as stream:
        bundle = json.load(stream)
    audit = json.loads(Path("artifacts/milestone-9/expanded-audit.json").read_text())
    if audit["bundle_sha256"] != digest(BUNDLE) or bundle["audit"]["protocol_sha256"] != digest(PLAN):
        raise ValueError("Expanded replay input/protocol mismatch")
    if bundle["audit"]["source_sha256"] != digest(Path(expanded_history.__file__)):
        raise ValueError("Expanded replay source changed; rebuild and audit before evaluating")
    config = ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text())
    if plan["refinement_budget_factor"] != "0.95" or config.max_age_seconds != plan["freshness_seconds"]:
        raise ValueError("Runtime rules differ from preregistered refinement/clock settings")
    output = evaluate(bundle, config, plan, progress=True)
    output["provenance"] = {"revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                            "bundle_sha256": digest(BUNDLE),
                            "source_sha256": {source_label(path): digest(path) for path in (
                                Path(__file__), Path(bankroll.__file__), Path(roi.__file__), PLAN)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(output, indent=2) + "\n").encode()
    if args.output.suffix == ".gz":
        with args.output.open("wb") as stream, gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as compressed:
            compressed.write(payload)
    else:
        args.output.write_bytes(payload)
    print(json.dumps({name: value["summary"] for name, value in output["policies"].items()}))


if __name__ == "__main__":
    main()
