import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from app.smoke import ReplayFixture
from app.sources import LiveConfig, MoneylineRules, OddsAPISource, RecordedSource, SnapshotSource

NOW = datetime(2026, 12, 4, 17, tzinfo=UTC)


def source_for(payload, config, handler=None):
    transport = httpx.MockTransport(handler or (
        lambda request: httpx.Response(200, json=payload, headers={"x-requests-remaining": "10"})
    ))
    return OddsAPISource(
        config, api_key="test-secret", client=httpx.Client(transport=transport),
        clock=lambda: NOW,
    )


def fetch(source: SnapshotSource):
    return source.fetch()


def test_recorded_and_live_sources_share_contract(tmp_path, provider_payload, live_config):
    source = source_for(provider_payload, live_config)
    snapshot = fetch(source)
    path = tmp_path / "snapshot.json"
    path.write_text(snapshot.model_dump_json())
    recorded = RecordedSource([path])
    assert fetch(recorded) == snapshot
    with pytest.raises(StopIteration):
        recorded.fetch()
    assert len(snapshot.quotes) == 3
    assert snapshot.quotes[0].market.outcome_ids == ("away", "draw", "home")
    assert snapshot.quotes[0].quoted_at.second == 59
    assert source.quota["x-requests-remaining"] == "10"


def test_recorded_source_accepts_m0_snapshots(tmp_path):
    fixture = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())
    paths = []
    for case in fixture.cases:
        path = tmp_path / f"{case.name}.json"
        path.write_text(case.snapshot.model_dump_json())
        paths.append(path)
    source = RecordedSource(paths)
    assert [source.fetch() for _ in paths] == [case.snapshot for case in fixture.cases]


def test_recorded_source_can_retry_repaired_file(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text("{}")
    source = RecordedSource([path])
    with pytest.raises(ValidationError):
        source.fetch()
    fixture = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())
    path.write_text(fixture.cases[0].snapshot.model_dump_json())
    assert source.fetch() == fixture.cases[0].snapshot


def test_request_contract(provider_payload, live_config):
    def handler(request):
        assert request.url.path == "/v4/sports/soccer_test/odds"
        assert dict(request.url.params) == {
            "markets": "h2h", "oddsFormat": "decimal", "bookmakers": "book-a",
        }
        assert request.headers["x-api-key"] == "test-secret"
        assert "test-secret" not in str(request.url)
        assert request.extensions["timeout"]["read"] == 10
        return httpx.Response(200, json=provider_payload)
    fetch(source_for(provider_payload, live_config, handler))


@pytest.mark.parametrize("mutation", ["started", "other_book", "other_market", "partial", "two_way"])
def test_live_coverage_boundaries(provider_payload, live_config, mutation):
    event = provider_payload[0]
    market = event["bookmakers"][0]["markets"][0]
    expected = 0
    if mutation == "started":
        event["commence_time"] = "2026-12-04T16:00:00Z"
    elif mutation == "other_book":
        event["bookmakers"][0]["key"] = "not-selected"
    elif mutation == "other_market":
        market["key"] = "h2h_h1"
    elif mutation == "partial":
        market["outcomes"].pop()
        expected = 2
    else:
        market["outcomes"].pop()
        live_config = LiveConfig(
            sport_key="soccer_test", books={"book-a": MoneylineRules(
                period="full_game", settlement_rules="includes_overtime", outcomes=2,
            )},
        )
        expected = 2
    assert len(fetch(source_for(provider_payload, live_config)).quotes) == expected


@pytest.mark.parametrize("mutation", ["sport", "duplicate", "unknown_outcome", "invalid_price", "future_quote"])
def test_malformed_live_response_fails_atomically(provider_payload, live_config, mutation):
    event = provider_payload[0]
    market = event["bookmakers"][0]["markets"][0]
    if mutation == "sport":
        event["sport_key"] = "other"
    elif mutation == "duplicate":
        market["outcomes"].append(market["outcomes"][0].copy())
    elif mutation == "unknown_outcome":
        market["outcomes"][0]["name"] = "Unknown"
    elif mutation == "invalid_price":
        market["outcomes"][0]["price"] = 1
    else:
        market["last_update"] = "2026-12-04T18:00:00Z"
    with pytest.raises(ValueError):
        fetch(source_for(provider_payload, live_config))


def test_live_http_errors_and_invalid_json(live_config):
    for status in (401, 429, 500):
        source = source_for(None, live_config, lambda request, status=status: httpx.Response(status))
        with pytest.raises(httpx.HTTPStatusError):
            source.fetch()
    source = source_for(None, live_config, lambda request: httpx.Response(200, text="{"))
    with pytest.raises(json.JSONDecodeError):
        source.fetch()


@pytest.mark.parametrize("price,fmt", [("+110", "american"), ("11/10", "fractional"), ("2.1", "decimal")])
def test_recorded_source_preserves_price_formats(tmp_path, price, fmt):
    fixture = ReplayFixture.model_validate_json(Path("tests/fixtures/pregame.json").read_text())
    payload = fixture.cases[0].snapshot.model_dump(mode="json")
    payload["quotes"][0].update(source_price=price, source_format=fmt)
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(payload))
    quote = RecordedSource([path]).fetch().quotes[0]
    assert quote.source_price == price
    assert quote.source_format == fmt
    assert str(quote.decimal_odds) == "2.10"
