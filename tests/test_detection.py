from datetime import timedelta
from pathlib import Path

import pytest

from app.detection import scan
from app.reference import enumerate_arbitrage
from app.smoke import ReplayFixture

FIXTURE = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())


@pytest.mark.parametrize("case", FIXTURE.cases, ids=lambda case: case.name)
@pytest.mark.parametrize("batch_size", [1, 8, 32768])
def test_fixture_candidates_agree_with_scalar(case, batch_size):
    snapshot = case.snapshot
    result = scan(snapshot, at=snapshot.captured_at, batch_size=batch_size)
    expected = enumerate_arbitrage(
        snapshot, replay_at=snapshot.captured_at, max_age=timedelta(seconds=60),
    )
    assert result == expected
    assert len(result) == case.expected_arbitrage_combinations
    for candidate in result:
        assert tuple(leg.outcome_id for leg in candidate.legs) == candidate.market.outcome_ids
        assert all(leg.market == candidate.market for leg in candidate.legs)


@pytest.mark.parametrize("batch_size", [0, -1, True, 1.5])
def test_invalid_batch_size(batch_size):
    with pytest.raises(ValueError, match="positive integer"):
        scan(FIXTURE.cases[0].snapshot, at=FIXTURE.cases[0].snapshot.captured_at, batch_size=batch_size)


def test_duplicate_quote_identity_is_rejected():
    snapshot = FIXTURE.cases[0].snapshot
    duplicate = snapshot.model_copy(update={"quotes": snapshot.quotes + snapshot.quotes[:1]})
    with pytest.raises(ValueError, match="Duplicate"):
        scan(duplicate, at=snapshot.captured_at)


def snapshot_with_prices(prices):
    from app.schemas import MarketKey, Quote, Snapshot

    base = FIXTURE.cases[0].snapshot
    outcomes = ("home", "away") if len(prices) == 2 else ("home", "draw", "away")
    market = MarketKey(
        event_id="math-case", market_type="moneyline", period="regulation",
        settlement_rules="regulation_only", outcome_ids=outcomes,
    )
    quotes = tuple(
        Quote(
            market=market, sportsbook_id=f"book-{index}", outcome_id=outcome,
            decimal_odds=price, source_price=price, source_format="decimal",
            quoted_at=base.captured_at, observed_at=base.captured_at,
        )
        for index, (outcome, price) in enumerate(zip(outcomes, prices))
    )
    return Snapshot(
        schema_version=1, snapshot_id="math-case", captured_at=base.captured_at,
        quotes=quotes,
    )


@pytest.mark.parametrize("prices,expected_return", [
    (("2.10", "2.10"), "0.05"),
    (("3.30", "3.30", "3.30"), "0.10"),
])
def test_candidate_return_and_leg_provenance(prices, expected_return):
    from decimal import Decimal

    snapshot = snapshot_with_prices(prices)
    candidate, = scan(snapshot, at=snapshot.captured_at)
    assert abs(candidate.theoretical_return - Decimal(expected_return)) < Decimal("1e-45")
    assert set(candidate.legs) == set(snapshot.quotes)
    assert tuple(leg.outcome_id for leg in candidate.legs) == candidate.market.outcome_ids


@pytest.mark.parametrize("prices,count", [
    (("2", "2"), 0),
    (("2", "3", "6"), 0),
    (("2", "2.000000000003999"), 0),
    (("2", "2.000000000004"), 0),
    (("2", "2.000000000004001"), 1),
    (("2", "4", "4.000000000015999"), 0),
    (("2", "4", "4.000000000016004"), 1),
])
def test_near_boundary_uses_decimal_confirmation(prices, count):
    snapshot = snapshot_with_prices(prices)
    result = scan(snapshot, at=snapshot.captured_at)
    assert len(result) == count
    assert result == enumerate_arbitrage(
        snapshot, replay_at=snapshot.captured_at, max_age=timedelta(seconds=60),
    )


def test_scan_cli_preserves_leg_fields_and_return(tmp_path):
    import json
    import subprocess
    import sys
    from decimal import Decimal

    snapshot = snapshot_with_prices(("2.1", "2.1"))
    path = tmp_path / "snapshot.json"
    path.write_text(snapshot.model_dump_json())
    result = subprocess.run([
        sys.executable, "-m", "app.ingest", "--scan", "--batch-size", "1",
        "replay", str(path),
    ], capture_output=True, text=True, check=True)
    payload = json.loads(result.stdout)
    candidate, = payload["candidates"]
    assert abs(Decimal(candidate["theoretical_return"]) - Decimal("0.05")) < Decimal("1e-45")
    assert {leg["sportsbook_id"] for leg in candidate["legs"]} == {"book-0", "book-1"}
    assert all(leg["quoted_at"] for leg in candidate["legs"])
    assert all(leg["source_price"] == "2.1" for leg in candidate["legs"])
