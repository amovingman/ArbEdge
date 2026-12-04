import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from app.ingestion import CurrentOdds, QuotaExhausted, RetryPolicy, poll_once
from app.schemas import Quote, Snapshot
from app.smoke import ReplayFixture
from app.sources import OddsAPISource

NOW = datetime(2026, 12, 4, 17, tzinfo=UTC)
BASE = ReplayFixture.model_validate_json(
    Path("tests/fixtures/pregame.json").read_text()
).cases[0].snapshot


def updated_snapshot(*, snapshot_id="update", seconds=1, quotes=None):
    return Snapshot(
        schema_version=1, snapshot_id=snapshot_id,
        captured_at=NOW + timedelta(seconds=seconds),
        quotes=BASE.quotes if quotes is None else quotes,
    )


def updated_quote(quote, **changes):
    return Quote.model_validate({**quote.model_dump(), **changes})


def test_duplicate_ingestion_is_idempotent_and_order_independent():
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    before = state.snapshot(at=NOW)
    state.ingest(BASE.model_copy(update={"quotes": BASE.quotes[::-1]}), at=NOW)
    assert state.snapshot(at=NOW) == before
    assert len(before.quotes) == 2


def test_id_conflict_and_duplicate_legs_leave_state_unchanged():
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    before = state.snapshot(at=NOW)
    with pytest.raises(ValueError, match="ID reused"):
        state.ingest(BASE.model_copy(update={"quotes": ()}), at=NOW)
    with pytest.raises(ValueError, match="Duplicate quote"):
        state.ingest(updated_snapshot(quotes=(BASE.quotes[0], BASE.quotes[0])), at=NOW + timedelta(seconds=1))
    assert state.snapshot(at=NOW) == before


def test_older_snapshot_and_equal_timestamp_conflict_are_atomic():
    state = CurrentOdds()
    newer = updated_snapshot()
    state.ingest(newer, at=NOW + timedelta(seconds=1))
    before = state.snapshot(at=NOW + timedelta(seconds=1))
    with pytest.raises(ValueError, match="Out-of-order"):
        state.ingest(BASE, at=NOW + timedelta(seconds=1))
    with pytest.raises(ValueError, match="Conflicting snapshots"):
        state.ingest(updated_snapshot(snapshot_id="conflict", quotes=()), at=NOW + timedelta(seconds=1))
    assert state.snapshot(at=NOW + timedelta(seconds=1)) == before


def test_quote_high_water_mark_blocks_old_price_and_suspension_resurrection():
    state = CurrentOdds()
    suspended = updated_quote(
        BASE.quotes[0], suspended=True, quoted_at=NOW + timedelta(seconds=1),
        observed_at=NOW + timedelta(seconds=1),
    )
    state.ingest(updated_snapshot(quotes=(suspended, BASE.quotes[1])), at=NOW + timedelta(seconds=1))
    assert len(state.snapshot(at=NOW + timedelta(seconds=1)).quotes) == 1
    # A delayed old price in a newer full poll cannot undo the suspension.
    state.ingest(updated_snapshot(snapshot_id="late", seconds=2), at=NOW + timedelta(seconds=2))
    assert len(state.snapshot(at=NOW + timedelta(seconds=2)).quotes) == 1
    recovered = updated_quote(
        suspended, suspended=False, observed_at=NOW + timedelta(seconds=3),
        quoted_at=NOW + timedelta(seconds=3), source_price="2.2", decimal_odds="2.2",
    )
    state.ingest(updated_snapshot(snapshot_id="recover", seconds=3, quotes=(recovered, BASE.quotes[1])), at=NOW + timedelta(seconds=3))
    assert len(state.snapshot(at=NOW + timedelta(seconds=3)).quotes) == 2


def test_successful_full_snapshot_removes_missing_legs():
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    state.ingest(updated_snapshot(quotes=()), at=NOW + timedelta(seconds=1))
    assert state.snapshot(at=NOW + timedelta(seconds=1)).quotes == ()


def test_expiry_future_quotes_and_invalid_clock():
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    assert len(state.snapshot(at=NOW + timedelta(seconds=60)).quotes) == 2
    assert state.snapshot(at=NOW + timedelta(seconds=61)).quotes == ()
    with pytest.raises(ValueError, match="unavailable"):
        CurrentOdds().ingest(BASE, at=NOW - timedelta(seconds=1))
    with pytest.raises(ValueError, match="timezone"):
        state.snapshot(at=NOW.replace(tzinfo=None))
    future = updated_quote(BASE.quotes[0], observed_at=NOW + timedelta(seconds=1))
    unavailable = BASE.model_copy(update={"snapshot_id": "future", "quotes": (future,)})
    future_state = CurrentOdds()
    future_state.ingest(unavailable, at=NOW)
    assert future_state.snapshot(at=NOW + timedelta(seconds=1)).quotes == ()


def test_duplicate_concurrent_ingestion_keeps_one_consistent_state():
    state = CurrentOdds()
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(lambda _: state.ingest(BASE, at=NOW), range(20)))
    assert state.snapshot(at=NOW).quotes == tuple(sorted(BASE.quotes, key=lambda quote: quote.model_dump_json()))


@pytest.fixture
def polling_source(live_config):
    clients = []
    def build(events):
        pending = iter(events)
        requests = []
        def handler(request):
            requests.append(request)
            event = next(pending)
            if isinstance(event, Exception):
                raise event
            return event
        client = httpx.Client(transport=httpx.MockTransport(handler))
        clients.append(client)
        return OddsAPISource(
            live_config, api_key="mock-secret", client=client, clock=lambda: NOW,
        ), requests
    yield build
    for client in clients:
        client.close()


def test_timeout_server_error_then_recovery_is_atomic(polling_source, provider_payload):
    source, requests = polling_source([
        httpx.ReadTimeout("timeout"), httpx.Response(503),
        httpx.Response(200, json=provider_payload),
    ])
    state = CurrentOdds()
    delays = []
    result = poll_once(source, state, clock=lambda: NOW, sleep=delays.append)
    assert len(requests) == 3
    assert delays == [1, 2]
    assert len(result.quotes) == 3
    assert result == state.snapshot(at=NOW)


@pytest.mark.parametrize("status", [400, 401, 403])
def test_permanent_errors_are_not_retried(polling_source, status):
    source, requests = polling_source([httpx.Response(status)])
    state = CurrentOdds()
    with pytest.raises(httpx.HTTPStatusError):
        poll_once(source, state, clock=lambda: NOW, sleep=lambda _: pytest.fail("slept"))
    assert len(requests) == 1
    assert state.snapshot(at=NOW).quotes == ()


@pytest.mark.parametrize("retry_after,expected", [
    ("3", 3), ("Fri, 04 Dec 2026 17:00:04 GMT", 4),
    ("nonsense", 1), ("NaN", 1),
])
def test_rate_limit_respects_retry_after(polling_source, provider_payload, retry_after, expected):
    source, requests = polling_source([
        httpx.Response(429, headers={"retry-after": retry_after}),
        httpx.Response(200, json=provider_payload),
    ])
    delays = []
    poll_once(source, CurrentOdds(), clock=lambda: NOW, sleep=delays.append)
    assert delays == [expected]
    assert len(requests) == 2


def test_long_retry_after_is_returned_to_caller(polling_source):
    source, requests = polling_source([httpx.Response(429, headers={"retry-after": "120"})])
    with pytest.raises(httpx.HTTPStatusError):
        poll_once(source, CurrentOdds(), clock=lambda: NOW, sleep=lambda _: pytest.fail("slept"))
    assert len(requests) == 1


@pytest.mark.parametrize("status", [401, 429])
def test_exhausted_quota_is_terminal(polling_source, status):
    source, requests = polling_source([
        httpx.Response(status, headers={"x-requests-remaining": "0"}),
    ])
    with pytest.raises(QuotaExhausted):
        poll_once(source, CurrentOdds(), clock=lambda: NOW, sleep=lambda _: pytest.fail("slept"))
    assert len(requests) == 1


def test_retry_exhaustion_preserves_state_and_next_poll_recovers(polling_source, provider_payload):
    source, requests = polling_source([
        httpx.ConnectError("offline"), httpx.ConnectError("offline"),
        httpx.Response(200, json=provider_payload),
    ])
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    before = state.snapshot(at=NOW)
    with pytest.raises(httpx.ConnectError):
        poll_once(source, state, policy=RetryPolicy(max_attempts=2), clock=lambda: NOW, sleep=lambda _: None)
    assert state.snapshot(at=NOW) == before
    # A later poll has a later acquisition clock and replaces the prior coverage.
    source._clock = lambda: NOW + timedelta(seconds=1)
    result = poll_once(source, state, clock=lambda: NOW + timedelta(seconds=1))
    assert len(result.quotes) == 3
    assert len(requests) == 3


def test_malformed_response_leaves_state_unchanged(polling_source):
    source, _ = polling_source([httpx.Response(200, json={"invalid": True})])
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    before = state.snapshot(at=NOW)
    with pytest.raises(ValueError):
        poll_once(source, state, clock=lambda: NOW)
    assert state.snapshot(at=NOW) == before


def test_replay_entry_point_is_repeatable(tmp_path):
    path = tmp_path / "snapshot.json"
    path.write_text(BASE.model_dump_json())
    command = [sys.executable, "-m", "app.ingest", "replay", str(path), str(path)]
    first = subprocess.run(command, capture_output=True, text=True, check=True)
    second = subprocess.run(command, capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout
    lines = [json.loads(line) for line in first.stdout.splitlines()]
    assert lines[0] == lines[1]
    assert lines[0]["sportsbooks"] == 2
    assert lines[0]["markets"] == 1
    assert len(lines[0]["probabilities"]) == 2


def test_late_quote_cannot_restore_leg_removed_by_full_snapshot():
    state = CurrentOdds()
    quote = updated_quote(
        BASE.quotes[0], quoted_at=NOW + timedelta(seconds=1),
        observed_at=NOW + timedelta(seconds=1),
    )
    state.ingest(updated_snapshot(quotes=(quote,)), at=NOW + timedelta(seconds=1))
    state.ingest(updated_snapshot(snapshot_id="removed", seconds=2, quotes=()), at=NOW + timedelta(seconds=2))
    state.ingest(updated_snapshot(snapshot_id="late", seconds=3), at=NOW + timedelta(seconds=3))
    assert BASE.quotes[0].outcome_id not in {
        quote.outcome_id for quote in state.snapshot(at=NOW + timedelta(seconds=3)).quotes
    }


@pytest.mark.parametrize("field,value", [
    ("period", "first_half"), ("line", "0.5"),
    ("settlement_rules", "regulation_only"),
])
def test_ingestion_never_pairs_mismatched_markets(field, value):
    from app.reference import count_arbitrage

    payload = BASE.quotes[1].model_dump()
    payload["market"][field] = value
    quote = Quote.model_validate(payload)
    snapshot = BASE.model_copy(update={"quotes": (BASE.quotes[0], quote)})
    state = CurrentOdds()
    state.ingest(snapshot, at=NOW)
    assert count_arbitrage(state.snapshot(at=NOW), replay_at=NOW, max_age=timedelta(seconds=60)) == 0


def test_conflicting_quote_version_cannot_partially_apply_a_snapshot():
    state = CurrentOdds()
    state.ingest(BASE, at=NOW)
    before = state.snapshot(at=NOW)
    changed = updated_quote(BASE.quotes[1], source_price="2.5", decimal_odds="2.5")
    valid = updated_quote(BASE.quotes[0], observed_at=NOW + timedelta(seconds=1))
    with pytest.raises(ValueError, match="Conflicting quotes"):
        state.ingest(updated_snapshot(quotes=(valid, changed)), at=NOW + timedelta(seconds=1))
    assert state.snapshot(at=NOW) == before


def test_replaying_sequence_twice_produces_identical_states():
    sequence = [
        BASE,
        updated_snapshot(),
        updated_snapshot(snapshot_id="empty", seconds=2, quotes=()),
    ]
    outputs = []
    for _ in range(2):
        state = CurrentOdds()
        run = []
        for snapshot in sequence:
            state.ingest(snapshot, at=snapshot.captured_at)
            run.append(state.snapshot(at=snapshot.captured_at).model_dump_json())
        outputs.append(run)
    assert outputs[0] == outputs[1]


def test_live_cli_uses_config_and_stops_when_credits_reach_zero(
    tmp_path, provider_payload, live_config, monkeypatch, capsys,
):
    from app.ingest import main

    now = datetime.now(UTC)
    provider_payload[0]["commence_time"] = (now + timedelta(hours=1)).isoformat()
    book = provider_payload[0]["bookmakers"][0]
    book["last_update"] = now.isoformat()
    book["markets"][0]["last_update"] = now.isoformat()
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["x-api-key"] == "test-only"
        return httpx.Response(200, json=provider_payload, headers={"x-requests-remaining": "0"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    config_path = tmp_path / "live.json"
    config_path.write_text(live_config.model_dump_json())
    monkeypatch.setenv("ODDS_API_KEY", "test-only")
    monkeypatch.setattr("app.ingest.httpx.Client", lambda: client)
    monkeypatch.setattr(sys, "argv", ["ingest", "live", str(config_path), "--polls", "2"])
    main()
    result = json.loads(capsys.readouterr().out)
    assert len(result["snapshot"]["quotes"]) == 3
    assert len(requests) == 1


def test_live_cli_requires_credentials(tmp_path, live_config, monkeypatch, capsys):
    from app.ingest import main

    config_path = tmp_path / "live.json"
    config_path.write_text(live_config.model_dump_json())
    monkeypatch.delenv("ODDS_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["ingest", "live", str(config_path)])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    assert "API key is required" in capsys.readouterr().err
