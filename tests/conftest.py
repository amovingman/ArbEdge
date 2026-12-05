import os
from uuid import uuid4

import pytest

from app.sources import LiveConfig, MoneylineRules
from app.storage import PostgresStore


@pytest.fixture
def provider_payload():
    return [{
        "id": "synthetic-event",
        "sport_key": "soccer_test",
        "commence_time": "2026-12-04T18:00:00Z",
        "home_team": "Home Club",
        "away_team": "Away Club",
        "bookmakers": [{
            "key": "book-a", "last_update": "2026-12-04T16:59:58Z",
            "markets": [{
                "key": "h2h", "last_update": "2026-12-04T16:59:59Z",
                "outcomes": [
                    {"name": "Home Club", "price": 3.3},
                    {"name": "Away Club", "price": 3.3},
                    {"name": "Draw", "price": 3.3},
                ],
            }],
        }],
    }]


@pytest.fixture
def live_config():
    return LiveConfig(
        sport_key="soccer_test",
        books={"book-a": MoneylineRules(
            period="regulation", settlement_rules="regulation_only", outcomes=3,
        )},
    )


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
