import gzip
import hashlib
import json
from functools import partial

from app.entry_selection import EntryControls, run_policy
from app.expanded_history import BUNDLE, settings
from app.mlb_history import ROOT
from app.roi import ComparisonConfig, PaperLedger, Settlement


def test_expanded_real_inputs_reproduce_winning_and_losing_seed_runs_without_raw_download():
    expected = json.loads((ROOT / "expanded-acceptance.json").read_text())
    assert hashlib.sha256(BUNDLE.read_bytes()).hexdigest() == expected["bundle_sha256"]
    with gzip.open(BUNDLE, "rt") as stream:
        bundle = json.load(stream)
    plan = settings()
    config = ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text())
    results = {key: Settlement.model_validate(value) for key, value in bundle["settlements"].items()}
    selected = {}
    for name, mode, refinements in (("legacy_kelly", "fractional_kelly", 0),
                                    ("refined_kelly", "fractional_kelly", plan["allocation_refinements"]),
                                    ("fixed_fraction", "fixed_fraction", 0)):
        selected[name] = [run_policy(bundle["records"], results, config.model_copy(update={"seed": seed}),
                                     EntryControls(), mode=mode,
                                     ledger_factory=partial(PaperLedger, allocation_refinements=refinements))
                          for seed in expected["selected_seeds"]]
    assert hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest() == expected["selected_runs_sha256"]
