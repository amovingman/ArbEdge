import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.mark.benchmark
def test_health_request_baseline(benchmark):
    """Development API baseline. Detector performance is measured in Milestone 5."""
    with TestClient(app) as client:
        response = benchmark(client.get, "/health")
    assert response.status_code == 200
