from datetime import UTC, datetime

import pytest

from app.detection import scan
from app.schemas import Snapshot
from tests.synthetic import synthetic_snapshot


@pytest.mark.parametrize("cursor,quotes,opportunities", [(0, 14, 6), (1, 14, 6), (4, 10, 4)])
def test_builtin_replay_coverage_and_roundtrip(cursor, quotes, opportunities):
    snapshot = synthetic_snapshot(cursor, datetime(2026, 12, 4, 17, tzinfo=UTC))
    assert len(snapshot.quotes) == quotes
    assert len({quote.sportsbook_id for quote in snapshot.quotes}) == 5
    assert len(scan(snapshot, at=snapshot.captured_at)) == opportunities
    assert Snapshot.model_validate_json(snapshot.model_dump_json()) == snapshot
