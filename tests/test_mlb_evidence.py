"""Reproduce the reported experiment from attributed, compact historical facts."""

import hashlib
import json

from app.mlb_experiment import evaluate
from app.mlb_history import ROOT, protocol
from app.roi import ComparisonConfig, Settlement


def test_published_wider_experiment_reproduces_from_all_original_candidate_frames():
    bundle = json.loads((ROOT / "evaluation-input.json").read_text())
    output = evaluate(bundle["records"],
                      {event: Settlement.model_validate(value) for event, value in bundle["settlements"].items()},
                      ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text()),
                      protocol(), json.loads((ROOT / "experiment-plan.json").read_text()))
    assert hashlib.sha256(json.dumps(output, sort_keys=True).encode()).hexdigest() == bundle["expected_report_sha256"]
