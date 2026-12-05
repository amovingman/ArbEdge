"""Versioned contracts shared by live adapters and recorded replay."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.odds import implied_probability, normalize_price

Identifier = Annotated[str, Field(min_length=1, pattern=r"^\S+$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MarketKey(Contract):
    event_id: Identifier
    market_type: Identifier
    period: Identifier
    settlement_rules: Identifier
    line: Annotated[Decimal, Field(allow_inf_nan=False)] | None = None
    outcome_ids: tuple[Identifier, ...]

    @field_validator("outcome_ids")
    @classmethod
    def canonical_outcomes(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) not in (2, 3) or len(set(values)) != len(values):
            raise ValueError("A market needs two or three unique outcome IDs")
        return tuple(sorted(values))


class Quote(Contract):
    market: MarketKey
    sportsbook_id: Identifier
    outcome_id: Identifier
    decimal_odds: Annotated[Decimal, Field(gt=1, allow_inf_nan=False)]
    source_price: Annotated[str, Field(min_length=1)]
    source_format: Literal["american", "decimal", "fractional"]
    quoted_at: AwareDatetime
    observed_at: AwareDatetime
    suspended: bool = False

    @field_validator("quoted_at", "observed_at")
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @property
    def implied_probability(self) -> Decimal:
        return implied_probability(self.decimal_odds)

    @model_validator(mode="after")
    def valid_quote(self) -> Self:
        if self.decimal_odds != normalize_price(self.source_price, self.source_format):
            raise ValueError("Normalized odds disagree with the source price")
        if self.outcome_id not in self.market.outcome_ids:
            raise ValueError("Quote outcome must belong to its market")
        if self.quoted_at > self.observed_at:
            raise ValueError("Quote timestamp must precede observation")
        return self


class EventInfo(Contract):
    home_team: str = Field(min_length=1)
    away_team: str = Field(min_length=1)
    commence_time: AwareDatetime


class Snapshot(Contract):
    schema_version: Literal[1]
    snapshot_id: Identifier
    captured_at: AwareDatetime
    quotes: tuple[Quote, ...]
    events: dict[Identifier, EventInfo] = Field(default_factory=dict, exclude_if=lambda value: not value)
    book_names: dict[Identifier, str] = Field(default_factory=dict, exclude_if=lambda value: not value)

    @field_serializer("events", "book_names")
    def sorted_metadata(self, value):
        return dict(sorted(value.items()))

    @field_validator("captured_at")
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)
