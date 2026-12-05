import json
from datetime import timedelta
from pathlib import Path

import pytest

from app.detection import scan
from app.reference import enumerate_arbitrage
from app.workloads import coverage, fixture_hash, workload


@pytest.mark.parametrize("sparse", [False, True])
def test_frozen_workload_hash_coverage_and_nonempty_output(sparse):
    snapshot = workload(sparse=sparse)
    expected = json.loads(Path("tests/fixtures/benchmark-workloads.json").read_text())["workloads"][
        "sparse" if sparse else "dense"
    ]
    actual = coverage(snapshot)
    assert fixture_hash(snapshot) == expected["sha256"]
    assert actual == {k: v for k, v in expected.items() if k != "sha256"}
    assert actual["two_way_markets"] == actual["three_way_markets"] == 500
    assert all(market["books"] == 15 for market in actual["per_market"])
    assert len(scan(snapshot, at=snapshot.captured_at)) == (396 if sparse else 718)


@pytest.mark.parametrize("sparse", [False, True])
def test_seeded_workload_scan_matches_full_scalar_oracle(sparse):
    snapshot = workload(sparse=sparse, groups=4)
    assert scan(snapshot, at=snapshot.captured_at) == enumerate_arbitrage(
        snapshot, replay_at=snapshot.captured_at, max_age=timedelta(seconds=60),
    )
