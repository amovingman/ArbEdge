import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.benchmark
def test_health_request_baseline(benchmark):
    """Development API baseline. Detector performance is measured in Milestone 5."""
    with TestClient(app) as client:
        response = benchmark(client.get, "/health")
    assert response.status_code == 200


@pytest.mark.benchmark
def test_recorded_detector_baseline(benchmark):
    """Small development fixture. Release workload is defined in Milestone 5."""
    from pathlib import Path

    from app.detection import scan
    from app.smoke import ReplayFixture

    fixture = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())
    snapshot = fixture.cases[1].snapshot
    result = benchmark(scan, snapshot, at=snapshot.captured_at)
    assert len(result) == 1
