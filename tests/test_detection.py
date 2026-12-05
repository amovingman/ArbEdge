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
