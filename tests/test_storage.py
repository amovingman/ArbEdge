import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from app.bankroll import PaperConfig, PaperPolicy
from app.cache import RedisCache
from app.schemas import Quote
from app.smoke import ReplayFixture
from app.storage import PostgresStore

pytestmark = pytest.mark.integration
BASE = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text()).cases[0].snapshot
NOW = datetime(2026, 12, 4, 17, tzinfo=UTC)


@pytest.fixture
def store():
    dsn = os.environ.get("ARBEDGE_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set ARBEDGE_TEST_DATABASE_URL for real PostgreSQL acceptance")
    value = PostgresStore(dsn)
    value.initialize()
    return value


@pytest.fixture
def source(store):
    name = f"test-{uuid4().hex}"
    yield name
    with store.connect() as connection:
        for table in ("arbedge_events", "arbedge_snapshots", "arbedge_streams"):
            connection.execute(f"DELETE FROM {table} WHERE source = %s", (name,))


def publish(store, source, snapshot=BASE, cursor=0, **kwargs):
    return store.publish(source, snapshot, cursor=cursor, label="Synthetic test", now=NOW, **kwargs)


def test_duplicate_writes_conflicts_and_restart_recovery(store, source):
    first = publish(store, source)
    assert publish(store, source, BASE.model_copy(update={"quotes": BASE.quotes[::-1]})) == first
    restarted = PostgresStore(store.dsn)
    assert restarted.read(source) == first
    with pytest.raises(ValueError, match="ID reused"):
        publish(store, source, BASE.model_copy(update={"quotes": ()}))
    assert restarted.read(source) == first
    assert len(store.history(source)) == 1


def test_concurrent_duplicate_publish_creates_one_revision(store, source):
    with ThreadPoolExecutor(max_workers=4) as executor:
        frames = list(executor.map(lambda _: publish(store, source), range(4)))
    assert all(frame.sequence == 1 for frame in frames)
    assert len(store.history(source)) == 1


def test_cursor_and_ingestion_watermarks_survive_restart(store, source):
    quote = Quote.model_validate({
        **BASE.quotes[0].model_dump(), "suspended": True,
        "quoted_at": NOW + timedelta(seconds=1), "observed_at": NOW + timedelta(seconds=1),
    })
    suspended = BASE.model_copy(update={
        "snapshot_id": "suspended", "captured_at": NOW + timedelta(seconds=1),
        "quotes": (quote, BASE.quotes[1]),
    })
    publish(store, source, suspended)
    delayed = BASE.model_copy(update={
        "snapshot_id": "delayed", "captured_at": NOW + timedelta(seconds=2),
    })
    frame = publish(PostgresStore(store.dsn), source, delayed, cursor=1)
    assert frame.cursor == 1
    assert len(frame.snapshot.quotes) == 1
    with pytest.raises(ValueError, match="cursor"):
        publish(store, source, delayed.model_copy(update={"snapshot_id": "bad-cursor"}), cursor=1)
    assert store.read(source) == frame


def test_expiration_is_a_durable_sequence_with_history(store, source):
    publish(store, source)
    expired = store.expire(source, now=NOW + timedelta(seconds=61))
    assert expired.sequence == 2
    assert expired.snapshot.quotes == ()
    assert store.expire(source, now=NOW + timedelta(seconds=62)).sequence == 2
    assert [frame.sequence for frame in store.history(source)] == [2, 1]
    assert store.history(source, before=2)[0].sequence == 1


def test_paper_exposure_survives_worker_restart(store, source):
    config = PaperConfig(policy=PaperPolicy(
        bankroll="1000", execution={"success_probability": "0.999", "failure_loss_fraction": "1"},
    ))
    first = publish(store, source, paper_config=config)
    assert first.paper_result.new_exposure == 20
    later = BASE.model_copy(update={"snapshot_id": "later", "captured_at": NOW + timedelta(seconds=1)})
    second = publish(PostgresStore(store.dsn), source, later, cursor=1)
    assert second.paper_result.new_exposure == 0
    assert sum(second.paper_config.policy.existing_event_exposure.values()) == 20


def test_redis_cache_rebuild_and_stale_writer_protection(store, source):
    url = os.environ.get("ARBEDGE_TEST_REDIS_URL")
    if not url:
        pytest.skip("Set ARBEDGE_TEST_REDIS_URL for real Redis acceptance")
    cache = RedisCache(url, ttl=60)
    frame = publish(store, source)
    data = {"sequence": frame.sequence, "snapshot": frame.snapshot.model_dump(mode="json")}
    cache.write(source, data)
    assert cache.read(source, 1) == data
    assert 0 < cache.client.ttl(f"arbedge:{source}:current") <= 60
    cache.write(source, {"sequence": 2, "value": "newer"})
    cache.write(source, data)
    assert cache.read(source, 2)["value"] == "newer"
    cache.client.delete(f"arbedge:{source}:current")
    assert cache.read(source, 1) is None
    cache.write(source, data)
    assert cache.read(source, 1) == data
    cache.client.delete(f"arbedge:{source}:current")


def test_redis_outage_is_independent_of_database(store, source):
    cache = RedisCache("redis://127.0.0.1:1")
    frame = publish(store, source)
    cache.write(source, {"sequence": frame.sequence})
    assert cache.read(source, frame.sequence) is None
    assert not cache.healthy()
    assert store.read(source) == frame
