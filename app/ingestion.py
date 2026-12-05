"""Atomic current odds state and bounded provider polling."""

import hashlib
import json
import math
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from threading import Lock
from typing import TYPE_CHECKING

import httpx
from pydantic import AwareDatetime, Field

from app.detection import scan
from app.odds import eligible_quotes
from app.schemas import Contract, EventInfo, MarketKey, Quote, Snapshot
from app.sources import SnapshotSource

if TYPE_CHECKING:
    from app.bankroll import PaperSession

QuoteKey = tuple[MarketKey, str, str]


def _quote_key(quote: Quote) -> QuoteKey:
    return quote.market, quote.sportsbook_id, quote.outcome_id


def _ordered(quotes: tuple[Quote, ...]) -> tuple[Quote, ...]:
    return tuple(sorted(quotes, key=lambda quote: quote.model_dump_json()))


class OddsCheckpoint(Contract):
    version: int = 1
    max_age_seconds: float
    current: tuple[Quote, ...]
    watermarks: tuple[Quote, ...]
    seen: dict[str, str]
    captured_at: AwareDatetime | None
    content: str | None
    events: dict[str, EventInfo] = Field(default_factory=dict)
    book_names: dict[str, str] = Field(default_factory=dict)


class CurrentOdds:
    """One source's full coverage per snapshot, with quote high-water marks.

    Missing legs are removed on a successful full snapshot. Older quotes cannot
    overwrite a newer quote or suspension. Expiry is evaluated at read time.
    """

    def __init__(self, *, max_age: timedelta = timedelta(seconds=60)):
        if max_age < timedelta(0):
            raise ValueError("Maximum quote age must be nonnegative")
        self.max_age = max_age
        self._current: dict[QuoteKey, Quote] = {}
        self._watermarks: dict[QuoteKey, Quote] = {}
        self._seen: dict[str, str] = {}
        self._captured_at: datetime | None = None
        self._content: str | None = None
        self._events: dict[str, EventInfo] = {}
        self._book_names: dict[str, str] = {}
        self._lock = Lock()

    def checkpoint(self) -> OddsCheckpoint:
        with self._lock:
            return OddsCheckpoint(
                max_age_seconds=self.max_age.total_seconds(),
                current=_ordered(tuple(self._current.values())),
                watermarks=_ordered(tuple(self._watermarks.values())),
                seen=dict(self._seen), captured_at=self._captured_at, content=self._content,
                events=self._events.copy(), book_names=self._book_names.copy(),
            )

    @classmethod
    def restore(cls, checkpoint: OddsCheckpoint) -> "CurrentOdds":
        if checkpoint.version != 1:
            raise ValueError("Unsupported odds checkpoint version")
        state = cls(max_age=timedelta(seconds=checkpoint.max_age_seconds))
        state._current = {_quote_key(quote): quote for quote in checkpoint.current}
        state._watermarks = {_quote_key(quote): quote for quote in checkpoint.watermarks}
        state._seen = dict(checkpoint.seen)
        state._captured_at = checkpoint.captured_at
        state._content = checkpoint.content
        state._events = checkpoint.events.copy()
        state._book_names = checkpoint.book_names.copy()
        return state

    def ingest(self, snapshot: Snapshot, *, at: datetime) -> None:
        eligible_quotes((), at=at, max_age=self.max_age)
        if snapshot.captured_at > at:
            raise ValueError("Snapshot is unavailable at ingestion time")
        canonical = snapshot.model_copy(update={"quotes": _ordered(snapshot.quotes)})
        digest = hashlib.sha256(canonical.model_dump_json().encode()).hexdigest()
        content = canonical.model_copy(update={"snapshot_id": "content"}).model_dump_json()
        with self._lock:
            if snapshot.snapshot_id in self._seen:
                if self._seen[snapshot.snapshot_id] != digest:
                    raise ValueError("Snapshot ID reused with different content")
                return
            if self._captured_at is not None:
                if snapshot.captured_at < self._captured_at:
                    raise ValueError("Out-of-order snapshot")
                if snapshot.captured_at == self._captured_at and content != self._content:
                    raise ValueError("Conflicting snapshots at the same timestamp")

            current: dict[QuoteKey, Quote] = {}
            watermarks = self._watermarks.copy()
            keys = set()
            for quote in canonical.quotes:
                key = _quote_key(quote)
                if key in keys:
                    raise ValueError("Duplicate quote identity in snapshot")
                keys.add(key)
                if quote.observed_at > snapshot.captured_at:
                    continue
                previous = watermarks.get(key)
                if previous is not None:
                    version = (quote.quoted_at, quote.observed_at)
                    prior_version = (previous.quoted_at, previous.observed_at)
                    if version < prior_version:
                        # Preserve only a still-present leg, including a suspension tombstone.
                        if key in self._current:
                            current[key] = previous
                        continue
                    if version == prior_version and quote != previous:
                        raise ValueError("Conflicting quotes at the same version")
                watermarks[key] = quote
                current[key] = quote

            self._events = canonical.events.copy()
            self._book_names = canonical.book_names.copy()
            self._current = current
            self._watermarks = watermarks
            self._seen[snapshot.snapshot_id] = digest
            self._captured_at = snapshot.captured_at
            self._content = content

    def snapshot(self, *, at: datetime) -> Snapshot:
        with self._lock:
            quotes = eligible_quotes(self._current.values(), at=at, max_age=self.max_age)
            quotes = tuple(q for q in quotes if q.market.event_id not in self._events
                           or self._events[q.market.event_id].commence_time > at)
            if self._captured_at is not None and at < self._captured_at:
                raise ValueError("Current state cannot be read before its latest snapshot")
            event_ids = {q.market.event_id for q in quotes}
            books = {q.sportsbook_id for q in quotes}
            view = Snapshot(
                schema_version=1, snapshot_id="current",
                captured_at=at, quotes=_ordered(quotes),
                events={key: value for key, value in self._events.items() if key in event_ids},
                book_names={key: value for key, value in self._book_names.items() if key in books},
            )
            digest = hashlib.sha256(view.model_dump_json().encode()).hexdigest()
            return view.model_copy(update={"snapshot_id": f"state-{digest}"})


class RetryPolicy(Contract):
    max_attempts: int = Field(default=3, ge=1, le=10)
    backoff_seconds: float = Field(default=1, ge=0, allow_inf_nan=False)
    max_delay_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)


class QuotaExhausted(RuntimeError):
    pass


def _retry_delay(
    response: httpx.Response | None, *, fallback: float, now: datetime,
) -> float:
    if response is None:
        return fallback
    retry_after = response.headers.get("retry-after")
    if retry_after is None:
        return fallback
    try:
        delay = float(retry_after)
    except ValueError:
        try:
            delay = (parsedate_to_datetime(retry_after) - now).total_seconds()
        except (ValueError, TypeError, OverflowError):
            return fallback
    return max(0, delay) if math.isfinite(delay) else fallback


def poll_once(
    source: SnapshotSource, state: CurrentOdds, *,
    policy: RetryPolicy | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    sleep: Callable[[float], None] = time.sleep,
) -> Snapshot:
    policy = policy or RetryPolicy()
    for attempt in range(policy.max_attempts):
        try:
            snapshot = source.fetch()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            response = exc.response if isinstance(exc, httpx.HTTPStatusError) else None
            if response is not None:
                if response.status_code in (401, 429) and response.headers.get("x-requests-remaining") == "0":
                    raise QuotaExhausted("Provider usage credits exhausted") from exc
                if response.status_code != 429 and not 500 <= response.status_code < 600:
                    raise
            if attempt + 1 == policy.max_attempts:
                raise
            delay = _retry_delay(
                response, fallback=policy.backoff_seconds * 2 ** attempt, now=clock(),
            )
            if delay > policy.max_delay_seconds:
                # Let the caller reschedule instead of retrying before the server's deadline.
                raise
            sleep(delay)
        else:
            now = clock()
            state.ingest(snapshot, at=now)
            return state.snapshot(at=now)
    raise AssertionError("Retry policy must allow at least one attempt")


def snapshot_summary(
    snapshot: Snapshot, *, include_candidates: bool = False, batch_size: int = 32768,
    max_age: timedelta = timedelta(seconds=60), paper_session: "PaperSession | None" = None,
) -> str:
    summary = {
        "snapshot": snapshot.model_dump(mode="json"),
        "sportsbooks": len({quote.sportsbook_id for quote in snapshot.quotes}),
        "markets": len({quote.market for quote in snapshot.quotes}),
        "probabilities": [str(quote.implied_probability) for quote in snapshot.quotes],
    }
    if include_candidates or paper_session is not None:
        candidates = scan(
            snapshot, at=snapshot.captured_at, max_age=max_age, batch_size=batch_size,
        )
        summary["candidates"] = [
            {**candidate.model_dump(mode="json"),
             "theoretical_return": str(candidate.theoretical_return)}
            for candidate in candidates
        ]
        if paper_session is not None:
            summary["paper_allocation"] = paper_session.allocate(snapshot, candidates).model_dump(mode="json")
    return json.dumps(summary)
