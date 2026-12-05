"""Recorded and optional live sources yielding the same Snapshot contract."""

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

import httpx
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter

from app.odds import normalize_price
from app.schemas import Contract, EventInfo, Identifier, MarketKey, Quote, Snapshot


class SnapshotSource(Protocol):
    def fetch(self) -> Snapshot: ...


class RecordedSource:
    """Read version-1 snapshot files in caller-supplied replay order."""

    def __init__(self, paths: Sequence[Path]):
        self._paths = iter(paths)
        self._pending: Path | None = None

    def fetch(self) -> Snapshot:
        if self._pending is None:
            self._pending = next(self._paths)
        snapshot = Snapshot.model_validate_json(self._pending.read_text())
        self._pending = None
        return snapshot


class MoneylineRules(Contract):
    """Explicit bookmaker settlement configuration for the selected sport."""

    display_name: str | None = None
    period: Identifier
    settlement_rules: Identifier
    outcomes: Literal[2, 3]


class LiveConfig(Contract):
    sport_key: str = Field(pattern=r"^[a-z0-9_]+$")
    books: dict[Identifier, MoneylineRules] = Field(min_length=1)
    timeout_seconds: float = Field(default=10, gt=0, allow_inf_nan=False)


class _Outcome(BaseModel):
    name: str
    price: Decimal = Field(gt=1, allow_inf_nan=False)


class _Market(BaseModel):
    key: str
    last_update: AwareDatetime | None = None
    outcomes: list[_Outcome]


class _Book(BaseModel):
    title: str | None = None
    key: str
    last_update: AwareDatetime
    markets: list[_Market]


class _Event(BaseModel):
    id: str
    sport_key: str
    commence_time: AwareDatetime
    home_team: str
    away_team: str
    bookmakers: list[_Book]


class OddsAPISource:
    """Poll pregame h2h. The caller owns the HTTP client and polling cadence."""

    def __init__(
        self, config: LiveConfig, *, api_key: str, client: httpx.Client,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        if not api_key.strip():
            raise ValueError("An API key is required for live polling")
        self.config = config
        self._api_key = api_key
        self._client = client
        self._clock = clock
        self.quota: dict[str, str | None] = {}

    def fetch(self) -> Snapshot:
        response = self._client.get(
            f"https://api.the-odds-api.com/v4/sports/{self.config.sport_key}/odds",
            params={
                "markets": "h2h", "oddsFormat": "decimal",
                "bookmakers": ",".join(sorted(self.config.books)),
            },
            headers={"x-api-key": self._api_key},
            timeout=self.config.timeout_seconds,
        )
        self.quota = {
            key: response.headers.get(key)
            for key in ("x-requests-remaining", "x-requests-used", "x-requests-last")
        }
        response.raise_for_status()
        observed_at = TypeAdapter(AwareDatetime).validate_python(self._clock()).astimezone(UTC)
        events = TypeAdapter(list[_Event]).validate_python(
            json.loads(response.text, parse_float=Decimal)
        )
        quotes = []
        event_info = {}
        book_names = {}
        for event in events:
            if event.sport_key != self.config.sport_key:
                raise ValueError("Unexpected sport in provider response")
            if event.commence_time <= observed_at:
                continue
            if event.home_team == event.away_team or "Draw" in (event.home_team, event.away_team):
                raise ValueError("Ambiguous provider outcome names")
            event_info[event.id] = EventInfo(home_team=event.home_team, away_team=event.away_team, commence_time=event.commence_time)
            for book in event.bookmakers:
                rules = self.config.books.get(book.key)
                if rules is None:
                    continue
                book_names[book.key] = book.title or rules.display_name or book.key
                outcome_names = {event.home_team: "home", event.away_team: "away"}
                if rules.outcomes == 3:
                    outcome_names["Draw"] = "draw"
                market_key = MarketKey(
                    event_id=event.id, market_type="moneyline", period=rules.period,
                    settlement_rules=rules.settlement_rules,
                    outcome_ids=tuple(outcome_names.values()),
                )
                for market in book.markets:
                    if market.key != "h2h":
                        continue
                    names = [outcome.name for outcome in market.outcomes]
                    if len(names) != len(set(names)) or set(names) - outcome_names.keys():
                        raise ValueError("Unexpected or duplicate h2h outcomes")
                    for outcome in market.outcomes:
                        price = str(outcome.price)
                        quotes.append(Quote(
                            market=market_key, sportsbook_id=book.key,
                            outcome_id=outcome_names[outcome.name],
                            source_price=price, source_format="decimal",
                            decimal_odds=normalize_price(price, "decimal"),
                            quoted_at=market.last_update or book.last_update,
                            observed_at=observed_at,
                        ))
        return Snapshot(
            schema_version=1, snapshot_id=f"live-{uuid4()}",
            captured_at=observed_at, quotes=tuple(quotes), events=event_info, book_names=book_names,
        )
