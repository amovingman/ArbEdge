import pytest
from pydantic import ValidationError

from app.schemas import MarketKey, Quote, Snapshot


@pytest.fixture
def quote_payload():
    return {
        "market": {
            "event_id": "event-1",
            "market_type": "moneyline",
            "period": "full_game",
            "settlement_rules": "includes_overtime",
            "outcome_ids": ["home", "away"],
        },
        "sportsbook_id": "book-a",
        "outcome_id": "home",
        "decimal_odds": "2.10",
        "source_price": "+110",
        "source_format": "american",
        "quoted_at": "2026-12-04T12:00:00-05:00",
        "observed_at": "2026-12-04T17:00:01Z",
    }


def test_quote_round_trip_and_canonical_identity(quote_payload):
    quote = Quote.model_validate(quote_payload)
    assert quote.quoted_at.isoformat() == "2026-12-04T17:00:00+00:00"
    assert Quote.model_validate_json(quote.model_dump_json()) == quote
    reordered = quote.market.model_copy(update={"outcome_ids": ("away", "home")})
    assert quote.market == reordered
    assert len({quote.market, reordered}) == 1


@pytest.mark.parametrize("field,value", [
    ("decimal_odds", "1"),
    ("decimal_odds", "NaN"),
    ("decimal_odds", "Infinity"),
    ("outcome_id", "draw"),
    ("sportsbook_id", ""),
    ("quoted_at", "2026-12-04T17:00:00"),
    ("quoted_at", "2026-12-04T18:00:00Z"),
    ("source_format", "unknown"),
])
def test_invalid_quote_rejected(quote_payload, field, value):
    quote_payload[field] = value
    with pytest.raises(ValidationError):
        Quote.model_validate(quote_payload)


@pytest.mark.parametrize("field,value", [
    ("period", "first_half"),
    ("settlement_rules", "regulation_only"),
    ("line", "0.5"),
    ("event_id", "another-event"),
    ("market_type", "spread"),
])
def test_market_identity_preserves_settlement_boundaries(quote_payload, field, value):
    market = MarketKey.model_validate(quote_payload["market"])
    assert market != MarketKey.model_validate({**quote_payload["market"], field: value})


@pytest.mark.parametrize("outcomes", [[], ["home"], ["home", "home"], ["a", "b", "c", "d"]])
def test_invalid_outcome_sets_rejected(quote_payload, outcomes):
    with pytest.raises(ValidationError):
        MarketKey.model_validate({**quote_payload["market"], "outcome_ids": outcomes})


def test_snapshot_version_and_unknown_fields_are_rejected(quote_payload):
    payload = {
        "schema_version": 1,
        "snapshot_id": "snapshot-1",
        "captured_at": "2026-12-04T17:00:02Z",
        "quotes": [quote_payload],
    }
    snapshot = Snapshot.model_validate(payload)
    assert Snapshot.model_validate_json(snapshot.model_dump_json()) == snapshot
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**payload, "schema_version": 2})
    with pytest.raises(ValidationError):
        Snapshot.model_validate({**payload, "typo": True})
