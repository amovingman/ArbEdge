"""Small independent scalar correctness oracle for normalized snapshots."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from itertools import product

from app.candidates import ARB_TOLERANCE, Candidate, candidate_order
from app.odds import eligible_quotes
from app.schemas import MarketKey, Quote, Snapshot


def enumerate_arbitrage(
    snapshot: Snapshot, *, replay_at: datetime, max_age: timedelta,
) -> tuple[Candidate, ...]:
    quotes = eligible_quotes(snapshot.quotes, at=replay_at, max_age=max_age)
    if snapshot.captured_at > replay_at:
        raise ValueError("Snapshot is unavailable at replay time")

    started = {key for key, event in snapshot.events.items() if event.commence_time <= replay_at}
    quotes = tuple(q for q in quotes if q.market.event_id not in started)
    identities = [(quote.market, quote.sportsbook_id, quote.outcome_id) for quote in snapshot.quotes]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate quote identity in snapshot")
    markets: dict[MarketKey, dict[str, list[Quote]]] = defaultdict(lambda: defaultdict(list))
    # Sorting ensures a canonical market representative independent of input order.
    for quote in sorted(quotes, key=lambda quote: quote.model_dump_json()):
        if quote.observed_at <= snapshot.captured_at:
            markets[quote.market][quote.outcome_id].append(quote)

    candidates = []
    with localcontext(Context(prec=50)):
        for market, outcomes in markets.items():
            for legs in product(*(outcomes[outcome] for outcome in market.outcome_ids)):
                implied_sum = sum(Decimal(1) / leg.decimal_odds for leg in legs)
                if implied_sum < 1 - ARB_TOLERANCE:
                    candidates.append(Candidate(market=market, legs=legs, implied_sum=implied_sum))
    return tuple(sorted(candidates, key=candidate_order))


def count_arbitrage(
    snapshot: Snapshot, *, replay_at: datetime, max_age: timedelta,
) -> int:
    return len(enumerate_arbitrage(snapshot, replay_at=replay_at, max_age=max_age))
