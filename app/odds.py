"""Odds conversions and clock-based quote eligibility."""

import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from decimal import Decimal, DecimalException, localcontext
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.schemas import Quote

OddsFormat = Literal["american", "decimal", "fractional"]


def normalize_price(price: str, odds_format: OddsFormat) -> Decimal:
    """Convert an original price with a fixed decimal precision."""
    if not isinstance(price, str):
        raise TypeError("Source price must be a string")
    value = price.strip()
    try:
        with localcontext() as context:
            context.prec = 34
            if odds_format == "decimal":
                if not re.fullmatch(r"[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value):
                    raise ValueError("Invalid decimal odds")
                result = Decimal(value)
            elif odds_format == "american":
                if not re.fullmatch(r"[+-]?[0-9]+", value):
                    raise ValueError("American odds must be an integer")
                american = Decimal(value)
                if abs(american) < 100:
                    raise ValueError("American odds magnitude must be at least 100")
                result = 1 + american / 100 if american > 0 else 1 + 100 / abs(american)
            elif odds_format == "fractional":
                if not re.fullmatch(r"[0-9]+/[0-9]+", value):
                    raise ValueError("Fractional odds must be numerator/denominator")
                numerator, denominator = map(Decimal, value.split("/"))
                if numerator <= 0 or denominator <= 0:
                    raise ValueError("Fractional odds must be positive")
                result = 1 + numerator / denominator
            else:
                raise ValueError("Unsupported odds format")
            if not result.is_finite() or result <= 1:
                raise ValueError("Decimal odds must be finite and greater than one")
            return +result
    except DecimalException as exc:
        raise ValueError("Odds cannot be represented") from exc


def implied_probability(decimal_odds: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 34
        if not decimal_odds.is_finite() or decimal_odds <= 1:
            raise ValueError("Decimal odds must be finite and greater than one")
        return Decimal(1) / decimal_odds


def eligible_quotes(
    quotes: Iterable["Quote"], *, at: datetime, max_age: timedelta
) -> tuple["Quote", ...]:
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Clock must be timezone-aware")
    if max_age < timedelta(0):
        raise ValueError("Maximum quote age must be nonnegative")
    return tuple(
        quote for quote in quotes
        if not quote.suspended
        and quote.observed_at <= at
        and timedelta(0) <= at - quote.quoted_at <= max_age
    )
