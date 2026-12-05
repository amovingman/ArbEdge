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


def random_snapshot(seed, dimensions):
    import random
    from datetime import timedelta
    from decimal import Decimal

    from app.schemas import MarketKey, Quote, Snapshot

    rng = random.Random(seed)
    base = FIXTURE.cases[0].snapshot
    outcomes = ["home", "away"] if dimensions == 2 else ["home", "draw", "away"]
    quotes = []
    for event in ("event-a", "event-b"):
        rng.shuffle(outcomes)
        market = MarketKey(
            event_id=event, market_type="moneyline", period="regulation",
            settlement_rules="regulation_only", outcome_ids=outcomes,
        )
        for book in range(1 + seed % 6):
            for outcome in outcomes:
                if rng.random() < 0.3:
                    continue
                price = str(Decimal(rng.randint(105, 550)) / 100)
                quoted_at = base.captured_at - timedelta(seconds=rng.choice([0, 1, 60, 61]))
                observed_at = base.captured_at + timedelta(seconds=rng.choice([0, 0, 0, 1]))
                quotes.append(Quote(
                    market=market, sportsbook_id=f"book-{book}", outcome_id=outcome,
                    decimal_odds=price, source_price=price, source_format="decimal",
                    quoted_at=quoted_at, observed_at=observed_at,
                    suspended=rng.random() < 0.1,
                ))
    rng.shuffle(quotes)
    return Snapshot(
        schema_version=1, snapshot_id=f"random-{seed}-{dimensions}",
        captured_at=base.captured_at, quotes=quotes,
    )


@pytest.mark.parametrize("dimensions", [2, 3])
@pytest.mark.parametrize("seed", range(40))
def test_randomized_candidates_and_order_match_scalar(seed, dimensions):
    import random

    snapshot = random_snapshot(seed, dimensions)
    expected = enumerate_arbitrage(
        snapshot, replay_at=snapshot.captured_at, max_age=timedelta(seconds=60),
    )
    for batch_size in (1, 7, 64):
        result = scan(snapshot, at=snapshot.captured_at, batch_size=batch_size)
        assert result == expected
    shuffled = list(snapshot.quotes)
    random.Random(seed + 1000).shuffle(shuffled)
    result = scan(snapshot.model_copy(update={"quotes": tuple(shuffled)}), at=snapshot.captured_at)
    assert [candidate.model_dump_json() for candidate in result] == [
        candidate.model_dump_json() for candidate in expected
    ]


@pytest.mark.parametrize("dimensions", [2, 3])
def test_broadcast_tensors_obey_batch_bound_and_keep_all_ties(dimensions, monkeypatch):
    from itertools import product

    import numpy as np

    snapshot = snapshot_with_prices(("3.3",) * dimensions)
    quotes = tuple(
        quote.model_copy(update={"sportsbook_id": f"book-{book}"})
        for book in range(5) for quote in snapshot.quotes
    )
    snapshot = snapshot.model_copy(update={"quotes": quotes})
    original = np.nonzero
    sizes = []
    def track(array):
        sizes.append(array.size)
        return original(array)
    monkeypatch.setattr("app.detection.np.nonzero", track)
    result = scan(snapshot, at=snapshot.captured_at, batch_size=7)
    assert len(sizes) > 1
    assert max(sizes) <= 7
    assert len(result) == 5 ** dimensions
    assert [tuple(leg.sportsbook_id for leg in candidate.legs) for candidate in result] == list(
        product([f"book-{book}" for book in range(5)], repeat=dimensions)
    )


def test_ranked_candidates_keep_lower_return_alternatives():
    from app.schemas import Quote

    snapshot = snapshot_with_prices(("2.4", "2.4"))
    quotes = []
    for book, prices in (("book-a", ("2.4", "2.4")), ("book-b", ("2.1", "2.2"))):
        for quote, price in zip(snapshot.quotes, prices):
            quotes.append(Quote.model_validate({
                **quote.model_dump(), "sportsbook_id": book,
                "source_price": price, "decimal_odds": price,
            }))
    result = scan(snapshot.model_copy(update={"quotes": tuple(quotes)}), at=snapshot.captured_at)
    assert len(result) == 4
    assert [tuple(leg.sportsbook_id for leg in candidate.legs) for candidate in result] == [
        ("book-a", "book-a"), ("book-b", "book-a"),
        ("book-a", "book-b"), ("book-b", "book-b"),
    ]
    assert [candidate.theoretical_return for candidate in result] == sorted(
        [candidate.theoretical_return for candidate in result], reverse=True,
    )


@pytest.mark.parametrize("field,value", [
    ("event_id", "other-event"), ("period", "first_half"),
    ("settlement_rules", "other-rules"), ("line", "0.5"), ("market_type", "spread"),
])
def test_mismatched_market_keys_never_form_candidates(field, value):
    from app.schemas import Quote

    snapshot = snapshot_with_prices(("2.4", "2.4"))
    payload = snapshot.quotes[0].model_dump()
    payload["market"][field] = value
    quotes = (Quote.model_validate(payload), snapshot.quotes[1])
    assert scan(snapshot.model_copy(update={"quotes": quotes}), at=snapshot.captured_at) == ()


def test_scan_handles_empty_unavailable_and_naive_clock():
    snapshot = FIXTURE.cases[0].snapshot
    assert scan(snapshot.model_copy(update={"quotes": ()}), at=snapshot.captured_at) == ()
    with pytest.raises(ValueError, match="unavailable"):
        scan(snapshot, at=snapshot.captured_at - timedelta(seconds=1))
    with pytest.raises(ValueError, match="timezone"):
        scan(snapshot, at=snapshot.captured_at.replace(tzinfo=None))


def test_scan_is_independent_of_ambient_decimal_context():
    from decimal import ROUND_DOWN, localcontext

    snapshot = snapshot_with_prices(("2", "2.000000000004001"))
    expected = scan(snapshot, at=snapshot.captured_at)
    with localcontext() as context:
        context.prec = 3
        context.rounding = ROUND_DOWN
        actual = scan(snapshot, at=snapshot.captured_at)
    assert actual == expected


def test_extreme_finite_odds_do_not_overflow_float_conversion():
    snapshot = snapshot_with_prices(("1e400", "1e400", "1e400"))
    result = scan(snapshot, at=snapshot.captured_at)
    assert result == enumerate_arbitrage(
        snapshot, replay_at=snapshot.captured_at, max_age=timedelta(seconds=60),
    )
    assert len(result) == 1


def test_scanner_never_reveals_future_observations_later():
    snapshot = FIXTURE.cases[-1].snapshot
    assert scan(snapshot, at=snapshot.captured_at + timedelta(seconds=1)) == ()


def test_custom_freshness_window_reaches_scan_cli(tmp_path):
    import json
    import subprocess
    import sys

    snapshot = snapshot_with_prices(("2.1", "2.1"))
    snapshot = snapshot.model_copy(update={"captured_at": snapshot.captured_at + timedelta(seconds=90)})
    path = tmp_path / "snapshot.json"
    path.write_text(snapshot.model_dump_json())
    result = subprocess.run([
        sys.executable, "-m", "app.ingest", "--scan", "--max-age-seconds", "120",
        "replay", str(path),
    ], capture_output=True, text=True, check=True)
    assert len(json.loads(result.stdout)["candidates"]) == 1


def test_equivalent_market_encodings_keep_oracle_serialization_with_unshared_objects():
    from decimal import Decimal

    from app.schemas import Quote

    base = snapshot_with_prices(("2.1", "2.1", "3.1"))
    quotes = tuple(Quote.model_validate({
        **quote.model_dump(),
        "market": {**quote.market.model_dump(), "line": Decimal(line)},
    }) for quote, line in zip(base.quotes, ("0.50", "0.5", "0.500")))
    snapshot = base.model_copy(update={"quotes": quotes})
    expected = enumerate_arbitrage(snapshot, replay_at=snapshot.captured_at,
                                   max_age=timedelta(seconds=60))
    for ordered in (quotes, quotes[::-1]):
        actual = scan(snapshot.model_copy(update={"quotes": ordered}), at=snapshot.captured_at)
        assert [c.model_dump_json() for c in actual] == [c.model_dump_json() for c in expected]
