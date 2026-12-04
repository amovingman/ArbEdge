import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from app.reference import count_arbitrage
from app.smoke import ReplayFixture

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "pregame.json"
FIXTURE = ReplayFixture.model_validate_json(FIXTURE_PATH.read_text())


@pytest.mark.parametrize("case", FIXTURE.cases, ids=lambda case: case.name)
def test_recorded_case_matches_expected_arbitrage(case):
    assert count_arbitrage(
        case.snapshot,
        replay_at=case.snapshot.captured_at,
        max_age=timedelta(seconds=FIXTURE.max_age_seconds),
    ) == case.expected_arbitrage_combinations


def test_smoke_entry_point():
    result = subprocess.run(
        [sys.executable, "-m", "app.smoke", str(FIXTURE_PATH)],
        capture_output=True, text=True, check=True,
    )
    assert '"cases_passed": 9' in result.stdout


def test_reference_rejects_future_snapshot():
    snapshot = FIXTURE.cases[0].snapshot
    with pytest.raises(ValueError, match="unavailable"):
        count_arbitrage(
            snapshot, replay_at=snapshot.captured_at - timedelta(seconds=1),
            max_age=timedelta(seconds=60),
        )


def test_freshness_boundary():
    snapshot = FIXTURE.cases[0].snapshot
    assert count_arbitrage(
        snapshot, replay_at=snapshot.captured_at + timedelta(seconds=60),
        max_age=timedelta(seconds=60),
    ) == 1
    assert count_arbitrage(
        snapshot, replay_at=snapshot.captured_at + timedelta(seconds=61),
        max_age=timedelta(seconds=60),
    ) == 0
