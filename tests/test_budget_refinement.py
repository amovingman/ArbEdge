import json
from decimal import Decimal
from itertools import pairwise

import pytest

from app.bankroll import PaperConfig, PaperPolicy, allocate_portfolio
from app.candidates import Candidate
from app.mlb_history import ROOT
from app.roi import ComparisonConfig


def rounding_case():
    bundle = json.loads((ROOT / "evaluation-input.json").read_text())
    frame = next(record for record in bundle["records"] if record["event_id"] == "mlb-823999")
    candidates = tuple(Candidate.model_validate(value) for value in frame["candidates"])
    comparison = ComparisonConfig.model_validate_json((ROOT / "comparison-config.json").read_text())
    return candidates, PaperConfig(policy=PaperPolicy(bankroll=comparison.bankroll, execution=comparison.execution),
                                   books={leg.sportsbook_id: comparison.terms for c in candidates for leg in c.legs})


def test_real_rounding_rejection_can_shrink_to_an_actionable_risk_compliant_plan():
    candidates, cfg = rounding_case()
    legacy = allocate_portfolio(candidates, cfg)
    assert not legacy.allocations and any(attempt.status == "risk_rejected" for attempt in legacy.attempts)
    refined = allocate_portfolio(candidates, cfg, max_refinements=12)
    plan, = refined.allocations
    accepted = next(attempt for attempt in refined.attempts if attempt.status == "accepted")
    assert plan.total_cost <= accepted.decision.budget
    assert plan.worst_profit > 0 and refined.new_exposure <= 200
    assert all(stake % Decimal("0.01") == 0 for stake in plan.stakes)
    assert all(Decimal(1) <= stake <= 1000 for stake in plan.stakes)
    assert plan.total_cost < legacy.attempts[-1].plan.total_cost
    rejected = [attempt for attempt in refined.attempts if attempt.status == "risk_rejected"]
    assert len(rejected) <= 12
    assert all(a.plan.total_cost > b.plan.total_cost for a, b in pairwise(rejected))


def test_refinement_is_opt_in_bounded_and_does_not_overwrite_legacy_settings():
    candidates, cfg = rounding_case()
    original = cfg.model_dump_json()
    assert allocate_portfolio(candidates, cfg) == allocate_portfolio(candidates, cfg, max_refinements=0)
    assert cfg.model_dump_json() == original
    with pytest.raises(ValueError, match="zero and 32"):
        allocate_portfolio(candidates, cfg, max_refinements=33)
    assert len(allocate_portfolio(candidates, cfg, max_refinements=1).attempts) <= len(candidates) * 2
