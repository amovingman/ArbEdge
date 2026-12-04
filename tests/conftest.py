import pytest

from app.sources import LiveConfig, MoneylineRules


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


