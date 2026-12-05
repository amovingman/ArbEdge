from datetime import timedelta
from decimal import Decimal

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.cache import RedisCache
from app.main import create_app
from app.schemas import Quote
from app.service import OpportunityService
from tests.test_storage import BASE, NOW

pytestmark = pytest.mark.integration


@pytest.fixture
def api(store, source, monkeypatch):
    import os

    clock = [NOW]
    store.publish(source, BASE, cursor=0, label="Synthetic fixture", now=NOW)
    cache = RedisCache(os.environ.get("ARBEDGE_TEST_REDIS_URL", "redis://127.0.0.1:1"))
    service = OpportunityService(store, cache, source=source, clock=lambda: clock[0])
    with TestClient(create_app(service)) as client:
        yield client, service, clock


def receive_kind(socket, kind):
    for _ in range(5):
        message = socket.receive_json()
        if message["type"] == kind:
            return message
    pytest.fail(f"No {kind} received")


def test_current_health_and_history_endpoints(api):
    client, service, _ = api
    payload = client.get("/api/opportunities").json()
    assert payload["sequence"] == 1
    assert len(payload["opportunities"]) == 1
    assert Decimal(payload["opportunities"][0]["preview"]["worst_profit"]) == 5
    assert client.get("/api/health").json()["postgres"]
    history = client.get("/api/history?limit=1").json()
    assert history["entries"][0]["opportunity_count"] == 1
    assert client.get("/api/history?limit=0").status_code == 422
    assert client.get("/api/history?before=1").json()["entries"] == []
    assert service.cache.read(service.source, 1) is not None


def test_initial_snapshot_delta_expiry_and_reconnect(api):
    client, _, clock = api
    with client.websocket_connect("/ws/opportunities") as socket:
        initial = socket.receive_json()
        assert initial["type"] == "snapshot"
        identifier = initial["opportunities"][0]["id"]
        clock[0] = NOW + timedelta(seconds=61)
        delta = receive_kind(socket, "delta")
        assert delta["previous_sequence"] == 1
        assert delta["sequence"] == 2
        assert delta["removed"] == [identifier]
        assert delta["source"]["freshness"] == "stale"
    with client.websocket_connect("/ws/opportunities?after=1") as socket:
        message = socket.receive_json()
        assert message["type"] == "snapshot"
        assert message["resync"]
        assert message["sequence"] == 2
        assert message["opportunities"] == []


def test_explicit_resync_and_missed_revisions(api, store, source):
    client, _, clock = api
    with client.websocket_connect("/ws/opportunities") as socket:
        assert socket.receive_json()["sequence"] == 1
        for cursor in (1, 2):
            moment = NOW + timedelta(seconds=cursor)
            quotes = tuple(Quote.model_validate({
                **quote.model_dump(), "quoted_at": moment, "observed_at": moment,
            }) for quote in BASE.quotes)
            snapshot = BASE.model_copy(update={
                "snapshot_id": f"update-{cursor}", "captured_at": moment, "quotes": quotes,
            })
            store.publish(source, snapshot, cursor=cursor, label="Synthetic fixture", now=moment)
        clock[0] = NOW + timedelta(seconds=2)
        socket.send_json({"type": "resync"})
        message = receive_kind(socket, "snapshot")
        assert message["sequence"] == 3
        assert message["resync"]
        assert len(message["opportunities"]) == 1


def test_redis_loss_does_not_interrupt_opportunities_or_clients(api, monkeypatch):
    import redis

    client, service, _ = api
    def unavailable(*args, **kwargs):
        raise redis.ConnectionError("Redis disconnected")
    monkeypatch.setattr(service.cache.client, "get", unavailable)
    monkeypatch.setattr(service.cache.client, "eval", unavailable)
    monkeypatch.setattr(service.cache.client, "ping", unavailable)
    assert client.get("/api/opportunities").status_code == 200
    assert client.get("/api/health").json()["status"] == "degraded"
    with client.websocket_connect("/ws/opportunities") as socket:
        assert len(socket.receive_json()["opportunities"]) == 1


def test_database_loss_and_recovery_on_same_websocket(api, monkeypatch):
    client, service, _ = api
    original = service.store.expire
    def unavailable(*args, **kwargs):
        raise psycopg.OperationalError("Database disconnected")
    with client.websocket_connect("/ws/opportunities") as socket:
        assert socket.receive_json()["type"] == "snapshot"
        monkeypatch.setattr(service.store, "expire", unavailable)
        assert client.get("/api/opportunities").status_code == 503
        assert client.get("/api/health").status_code == 503
        message = receive_kind(socket, "status")
        assert message["state"] == "unavailable"
        monkeypatch.setattr(service.store, "expire", original)
        socket.send_json({"type": "resync"})
        recovered = receive_kind(socket, "snapshot")
        assert recovered["sequence"] == 1
        assert recovered["resync"]


def test_client_disconnect_does_not_affect_another_client(api):
    client, _, _ = api
    with client.websocket_connect("/ws/opportunities") as first:
        assert first.receive_json()["sequence"] == 1
        with client.websocket_connect("/ws/opportunities") as second:
            assert second.receive_json()["sequence"] == 1
        first.send_json({"type": "resync"})
        assert receive_kind(first, "snapshot")["sequence"] == 1


def test_solver_numeric_range_failure_does_not_hide_opportunities(api, store, source):
    client, _, clock = api
    moment = NOW + timedelta(seconds=1)
    quotes = tuple(Quote.model_validate({
        **quote.model_dump(), "source_price": "1e400", "decimal_odds": "1e400",
        "quoted_at": moment, "observed_at": moment,
    }) for quote in BASE.quotes)
    snapshot = BASE.model_copy(update={
        "snapshot_id": "extreme-price", "captured_at": moment, "quotes": quotes,
    })
    store.publish(source, snapshot, cursor=1, label="Numeric-range fixture", now=moment)
    clock[0] = moment
    response = client.get("/api/opportunities")
    assert response.status_code == 200
    opportunity, = response.json()["opportunities"]
    assert opportunity["preview"]["status"] == "solver_error"
    assert opportunity["preview"]["stakes"] == []
    assert Decimal(opportunity["return_percent"]).is_finite()


def test_real_feed_labels_and_event_start_expiration_survive_storage(api, store):
    from app.schemas import EventInfo

    client, service, clock = api
    now = clock[0] + timedelta(seconds=1)
    event_id = BASE.quotes[0].market.event_id
    snapshot = BASE.model_copy(update={
        "snapshot_id": "provider-metadata", "captured_at": now,
        "events": {event_id: EventInfo(home_team="Home Team", away_team="Away Team",
                                       commence_time=now + timedelta(seconds=2))},
        "book_names": {q.sportsbook_id: f"Provider {q.sportsbook_id}" for q in BASE.quotes},
    })
    store.publish(service.source, snapshot, cursor=1, label="Mocked provider response", now=now)
    clock[0] = now
    data = client.get("/api/opportunities").json()
    assert data["opportunities"][0]["event_name"] == "Home Team vs Away Team"
    assert data["opportunities"][0]["sportsbook_names"] == snapshot.book_names
    clock[0] = now + timedelta(seconds=2)
    assert client.get("/api/opportunities").json()["opportunities"] == []
