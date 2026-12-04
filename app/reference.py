"""Small scalar correctness oracle for replay fixtures.

The production vectorized scan and its benchmark are Milestones 2 and 5.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import product

from app.odds import eligible_quotes
from app.schemas import MarketKey, Quote, Snapshot


def count_arbitrage(
    snapshot: Snapshot, *, replay_at: datetime, max_age: timedelta
) -> int:
    quotes = eligible_quotes(snapshot.quotes, at=replay_at, max_age=max_age)
    if snapshot.captured_at > replay_at:
        raise ValueError("Snapshot is unavailable at replay time")

    markets: dict[MarketKey, dict[str, list[Quote]]] = defaultdict(lambda: defaultdict(list))
    for quote in quotes:
        markets[quote.market][quote.outcome_id].append(quote)

    count = 0
    for market, outcomes in markets.items():
        for legs in product(*(outcomes[outcome] for outcome in market.outcome_ids)):
            implied_sum = sum(Decimal(1) / leg.decimal_odds for leg in legs)
            if implied_sum < Decimal(1) - Decimal("1e-12"):
                count += 1
    return count
