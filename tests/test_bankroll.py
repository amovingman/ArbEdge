from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.bankroll import (
    ExecutionRisk,
    PaperConfig,
    PaperPolicy,
    PaperSession,
    allocate_portfolio,
    budget_decision,
)
from app.detection import scan
from app.schemas import MarketKey, Quote
from app.smoke import ReplayFixture
from app.staking import BookTerms

BASE = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text()).cases[0].snapshot


def candidates_for(event="synthetic-event"):
    quotes = []
    for quote in BASE.quotes:
        payload = quote.model_dump()
        payload["market"]["event_id"] = event
        quotes.append(Quote.model_validate(payload))
    snapshot = BASE.model_copy(update={"quotes": tuple(quotes)})
    return scan(snapshot, at=snapshot.captured_at)


def policy(**updates):
    return PaperPolicy.model_validate({
        "bankroll": "1000",
        "execution": {"success_probability": "0.999", "failure_loss_fraction": "1"},
        **updates,
    })


def test_fractional_kelly_matches_binary_log_growth_optimum():
    import math

    model = policy(
        execution={"success_probability": "0.6", "failure_loss_fraction": "1"},
        kelly_fraction="0.5", per_event_fraction="1", aggregate_fraction="1",
    )
    decision = budget_decision(Decimal(1), model)
    assert decision.full_kelly_fraction == Decimal("0.2")
    assert decision.budget == 100
    assert decision.fixed_fraction_budget == 10
    full = float(decision.full_kelly_fraction)
    def growth(fraction):
        return 0.6 * math.log1p(fraction) + 0.4 * math.log1p(-fraction)
    assert growth(full) >= growth(full - 0.01)
    assert growth(full) >= growth(full + 0.01)


@pytest.mark.parametrize("execution", [
    {"success_probability": "0", "failure_loss_fraction": "1"},
    {"success_probability": "0.9", "failure_loss_fraction": "1"},
])
def test_negative_execution_edge_has_zero_kelly_budget(execution):
    decision = budget_decision(Decimal("0.05"), policy(execution=execution))
    assert decision.budget == 0


def test_missing_execution_model_has_zero_exposure_in_both_modes():
    for mode in ("fractional_kelly", "fixed_fraction"):
        model = policy(execution=None, mode=mode)
        result = allocate_portfolio(candidates_for(), PaperConfig(policy=model))
        assert result.new_exposure == 0
        assert result.allocations == ()
        assert "missing" in result.reason
        assert budget_decision(Decimal("0.05"), model).budget == 0


def test_fixed_fraction_baseline_and_exposure_caps():
    model = policy(
        mode="fixed_fraction", fixed_fraction="0.1",
        per_event_fraction="0.05", aggregate_fraction="0.1",
    )
    decision = budget_decision(Decimal("0.05"), model, event_used=Decimal(40), total_used=Decimal(95))
    assert decision.budget == 5
    assert decision.fixed_fraction_budget == 5


def test_zero_loss_and_certain_execution_boundaries():
    for execution in (
        {"success_probability": "1", "failure_loss_fraction": "1"},
        {"success_probability": "0.5", "failure_loss_fraction": "0"},
    ):
        decision = budget_decision(Decimal("0.05"), policy(execution=execution))
        assert decision.full_kelly_fraction == 1
        assert decision.budget == 20


def test_portfolio_shares_aggregate_cost_and_book_limits():
    candidates = candidates_for("event-a") + candidates_for("event-b")
    books = {leg.sportsbook_id: BookTerms(max_total_stake="15") for leg in candidates[0].legs}
    result = allocate_portfolio(candidates, PaperConfig(
        policy=policy(aggregate_fraction="0.03"), books=books,
    ))
    assert len(result.allocations) == 2
    assert result.new_exposure == 30
    assert max(result.event_exposure.values()) <= 20
    assert all(stake <= 15 for stake in result.book_stakes.values())
    assert all(plan.worst_profit > 0 for plan in result.allocations)
    assert all(attempt.plan.total_cost <= attempt.decision.budget for attempt in result.attempts if attempt.status == "accepted")


def test_one_candidate_per_event_and_deterministic_order():
    candidates = candidates_for()
    alternative = candidates_for()[0]
    different_market = MarketKey.model_validate({
        **alternative.market.model_dump(), "period": "other-period",
    })
    alternative = alternative.model_copy(update={
        "market": different_market,
        "legs": tuple(leg.model_copy(update={"market": different_market}) for leg in alternative.legs),
    })
    first = allocate_portfolio(candidates + (alternative,), PaperConfig(policy=policy()))
    second = allocate_portfolio((alternative,) + candidates, PaperConfig(policy=policy()))
    assert first == second
    assert len(first.allocations) == 1


def test_existing_exposure_reduces_new_reservations():
    candidate, = candidates_for()
    model = policy(
        existing_event_exposure={candidate.market.event_id: "15"},
        existing_book_stakes={candidate.legs[0].sportsbook_id: "7.5", candidate.legs[1].sportsbook_id: "7.5"},
    )
    result = allocate_portfolio((candidate,), PaperConfig(policy=model))
    assert result.new_exposure <= 5
    assert result.event_exposure[candidate.market.event_id] <= 20


def test_no_risk_model_input_is_invented():
    with pytest.raises(ValidationError):
        ExecutionRisk(success_probability="0.99")
    with pytest.raises(ValidationError):
        PaperPolicy(bankroll="100", existing_book_stakes={"book": "1"})
    with pytest.raises(ValidationError):
        policy(kelly_fraction="1.1")


def test_paper_session_duplicate_and_later_polls_do_not_double_reserve():
    from datetime import timedelta

    session = PaperSession(PaperConfig(policy=policy()))
    candidates = candidates_for()
    first = session.allocate(BASE, candidates)
    assert session.allocate(BASE, candidates) == first
    later = BASE.model_copy(update={
        "snapshot_id": "later", "captured_at": BASE.captured_at + timedelta(seconds=1),
    })
    second = session.allocate(later, candidates)
    assert second.new_exposure == 0
    assert first.new_exposure == 20
    assert session.config.policy.existing_event_exposure[candidates[0].market.event_id] == 20


def test_paper_session_conflict_is_atomic():
    session = PaperSession(PaperConfig(policy=policy()))
    first = session.allocate(BASE, candidates_for())
    with pytest.raises(ValueError, match="ID reused"):
        session.allocate(BASE.model_copy(update={"quotes": ()}), ())
    assert session.allocate(BASE, candidates_for()) == first


def test_paper_cli_replay_is_repeatable_and_reserves_once(tmp_path):
    import json
    import subprocess
    import sys

    path = tmp_path / "snapshot.json"
    path.write_text(BASE.model_dump_json())
    config = tmp_path / "paper.json"
    config.write_text(PaperConfig(policy=policy()).model_dump_json())
    command = [
        sys.executable, "-m", "app.ingest", "--paper-config", str(config),
        "replay", str(path), str(path),
    ]
    first = subprocess.run(command, capture_output=True, text=True, check=True)
    second = subprocess.run(command, capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout
    lines = [json.loads(line) for line in first.stdout.splitlines()]
    assert lines[0] == lines[1]
    allocation = lines[0]["paper_allocation"]
    assert Decimal(allocation["new_exposure"]) == 20
    assert len(allocation["allocations"]) == 1
    assert allocation["policy"]["execution"]["success_probability"] == "0.999"
    assert all("assumptions" in plan for plan in allocation["allocations"])


def test_session_reservations_are_safe_under_concurrent_replay():
    from concurrent.futures import ThreadPoolExecutor

    session = PaperSession(PaperConfig(policy=policy()))
    candidates = candidates_for()
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: session.allocate(BASE, candidates), range(8)))
    assert all(result == results[0] for result in results)
    assert session.config.policy.existing_event_exposure[candidates[0].market.event_id] == 20


def test_returned_maps_cannot_modify_session_exposure():
    session = PaperSession(PaperConfig(policy=policy()))
    result = session.allocate(BASE, candidates_for())
    result.event_exposure.clear()
    config = session.config
    config.policy.existing_event_exposure.clear()
    duplicate = session.allocate(BASE.model_copy(update={"quotes": BASE.quotes[::-1]}), candidates_for())
    assert duplicate.new_exposure == 20
    assert sum(session.config.policy.existing_event_exposure.values()) == 20


def test_risk_budget_is_recomputed_after_final_rounding(monkeypatch):
    from app.staking import StakeRequest, allocate

    candidate, = candidates_for()
    probe = allocate(candidate, StakeRequest(budget="100"))
    probe = probe.model_copy(update={"worst_profit": Decimal(10)})
    final = allocate(candidate, StakeRequest(budget="56"))
    plans = iter((probe, final))
    monkeypatch.setattr("app.bankroll.allocate", lambda *args, **kwargs: next(plans))
    model = policy(
        bankroll="100", kelly_fraction="1", per_event_fraction="1", aggregate_fraction="1",
        execution={"success_probability": "0.96", "failure_loss_fraction": "1"},
    )
    result = allocate_portfolio((candidate,), PaperConfig(policy=model))
    assert result.allocations == ()
    assert result.new_exposure == 0
    assert result.attempts[0].status == "risk_rejected"


def test_portfolio_skips_unusable_books_and_finds_alternative():
    candidate, = candidates_for()
    alternative_legs = tuple(
        Quote.model_validate({
            **leg.model_dump(), "sportsbook_id": f"alternative-{i}",
            "decimal_odds": "2.05", "source_price": "2.05",
        }) for i, leg in enumerate(candidate.legs)
    )
    snapshot = BASE.model_copy(update={"quotes": BASE.quotes + alternative_legs})
    candidates = scan(snapshot, at=snapshot.captured_at)
    config = PaperConfig(
        policy=policy(),
        books={leg.sportsbook_id: BookTerms(max_total_stake="0") for leg in candidate.legs},
    )
    result = allocate_portfolio(candidates, config)
    assert len(result.allocations) == 1
    assert all(leg.sportsbook_id.startswith("alternative") for leg in result.allocations[0].candidate.legs)


def test_empty_bankroll_and_exhausted_cap_allocate_zero():
    for model in (
        policy(bankroll="0"),
        policy(existing_event_exposure={"old-event": "100"}),
    ):
        result = allocate_portfolio(candidates_for(), PaperConfig(policy=model))
        assert result.allocations == ()
        assert result.new_exposure == 0


def test_session_rejects_candidates_absent_from_snapshot():
    session = PaperSession(PaperConfig(policy=policy()))
    with pytest.raises(ValueError, match="belong"):
        session.allocate(BASE, candidates_for("unavailable-event"))
    assert session.config.policy.existing_event_exposure == {}


@pytest.mark.parametrize("mode", ["fractional_kelly", "fixed_fraction"])
def test_policy_target_subtracts_existing_event_exposure(mode):
    model = policy(
        mode=mode, kelly_fraction="0.5", fixed_fraction="0.1",
        per_event_fraction="1", aggregate_fraction="1",
        execution={"success_probability": "0.6", "failure_loss_fraction": "1"},
    )
    decision = budget_decision(
        Decimal(1), model, event_used=Decimal(70), total_used=Decimal(70),
    )
    assert decision.budget == 30


def test_repeated_polls_cannot_exceed_kelly_target_below_event_cap():
    from datetime import timedelta

    model = policy(
        bankroll="1000", kelly_fraction="0.5",
        per_event_fraction="1", aggregate_fraction="1",
        execution={"success_probability": "0.96", "failure_loss_fraction": "1"},
    )
    session = PaperSession(PaperConfig(policy=model))
    candidates = candidates_for()
    first = session.allocate(BASE, candidates)
    assert first.new_exposure == 80
    later = BASE.model_copy(update={
        "snapshot_id": "next", "captured_at": BASE.captured_at + timedelta(seconds=1),
    })
    second = session.allocate(later, candidates)
    assert second.new_exposure == 0
    assert sum(session.config.policy.existing_event_exposure.values()) == 80


def test_out_of_order_paper_snapshots_are_rejected():
    from datetime import timedelta

    session = PaperSession(PaperConfig(policy=policy()))
    session.allocate(BASE, candidates_for())
    older = BASE.model_copy(update={
        "snapshot_id": "older", "captured_at": BASE.captured_at - timedelta(seconds=1),
    })
    with pytest.raises(ValueError, match="Out-of-order"):
        session.allocate(older, ())


def test_policy_budget_can_be_too_small_for_valid_increments():
    result = allocate_portfolio(candidates_for(), PaperConfig(policy=policy(
        mode="fixed_fraction", fixed_fraction="0.00001",
    )))
    assert result.new_exposure == 0
    assert result.allocations == ()
    assert result.attempts[0].status == "allocation_rejected"
    assert result.attempts[0].plan.status == "no_profit"


def test_live_cli_keeps_paper_exposure_across_polls(
    tmp_path, provider_payload, live_config, monkeypatch, capsys,
):
    import json
    import sys
    from datetime import UTC, datetime, timedelta

    import httpx

    from app.ingest import main

    now = datetime.now(UTC)
    provider_payload[0]["commence_time"] = (now + timedelta(hours=1)).isoformat()
    book = provider_payload[0]["bookmakers"][0]
    book["last_update"] = now.isoformat()
    book["markets"][0]["last_update"] = now.isoformat()
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=provider_payload),
    ))
    live_path = tmp_path / "live.json"
    live_path.write_text(live_config.model_dump_json())
    paper_path = tmp_path / "paper.json"
    paper_path.write_text(PaperConfig(policy=policy()).model_dump_json())
    monkeypatch.setenv("ODDS_API_KEY", "mock-only")
    monkeypatch.setattr("app.ingest.httpx.Client", lambda: client)
    monkeypatch.setattr("app.ingest.time.sleep", lambda _: None)
    monkeypatch.setattr(sys, "argv", [
        "ingest", "--paper-config", str(paper_path),
        "live", str(live_path), "--polls", "2",
    ])
    main()
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(rows) == 2
    assert Decimal(rows[0]["paper_allocation"]["new_exposure"]) > 0
    assert Decimal(rows[1]["paper_allocation"]["new_exposure"]) == 0
    assert sum(Decimal(value) for value in rows[1]["paper_allocation"]["event_exposure"].values()) <= 20
