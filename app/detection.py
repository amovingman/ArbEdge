"""Bounded NumPy enumeration of two-way and three-way book combinations."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from itertools import product
from math import isqrt

import numpy as np

from app.candidates import ARB_TOLERANCE, Candidate, candidate_order
from app.odds import eligible_quotes
from app.schemas import Quote, Snapshot


def scan(
    snapshot: Snapshot, *, at: datetime, max_age: timedelta = timedelta(seconds=60),
    batch_size: int = 32768,
) -> tuple[Candidate, ...]:
    """Return every qualifying combination, ranked by increasing implied sum.

    batch_size bounds each broadcast tensor, while returned candidates occupy
    memory proportional to the number of qualifying combinations.
    """
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("Batch size must be a positive integer")
    quotes = eligible_quotes(snapshot.quotes, at=at, max_age=max_age)
    if snapshot.captured_at > at:
        raise ValueError("Snapshot is unavailable at scan time")
    # Reuse identities only within this scan. Frozen MarketKey objects are often
    # shared by many quotes; avoid Pydantic hashing and serialization per quote.
    identities: dict[int, tuple] = {}
    for quote in snapshot.quotes:
        market = quote.market
        if id(market) not in identities:
            identities[id(market)] = (
                market.event_id, market.market_type, market.period,
                market.settlement_rules, market.line, market.outcome_ids,
            )
    started = {key for key, event in snapshot.events.items() if event.commence_time <= at}
    quotes = tuple(q for q in quotes if q.market.event_id not in started)
    seen = set()
    for quote in snapshot.quotes:
        identity = (identities[id(quote.market)], quote.sportsbook_id, quote.outcome_id)
        if identity in seen:
            raise ValueError("Duplicate quote identity in snapshot")
        seen.add(identity)

    groups: dict[tuple, list[Quote]] = defaultdict(list)
    for quote in quotes:
        if quote.observed_at <= snapshot.captured_at:
            groups[identities[id(quote.market)]].append(quote)
    candidates: list[Candidate] = []
    with localcontext(Context(prec=50)):
        threshold = float(1 - ARB_TOLERANCE) + 8 * np.finfo(np.float64).eps
    for group in groups.values():
        # Quote JSON starts with market JSON. The smallest serialized market
        # matches the oracle's representative, including equivalent line encodings.
        representatives = {id(quote.market): quote.market for quote in group}
        market = min(representatives.values(), key=lambda market: market.model_dump_json())
        books = sorted({quote.sportsbook_id for quote in group})
        book_indices = {book: index for index, book in enumerate(books)}
        outcome_indices = {outcome: index for index, outcome in enumerate(market.outcome_ids)}
        dimensions = len(market.outcome_ids)
        probabilities = np.full((dimensions, len(books)), np.inf)
        lookup: dict[tuple[int, int], Quote] = {}
        with localcontext(Context(prec=34)):
            one = Decimal(1)
            for quote in group:
                index = (outcome_indices[quote.outcome_id], book_indices[quote.sportsbook_id])
                probabilities[index] = float(one / quote.decimal_odds)
                lookup[index] = quote
        if not np.all(np.any(np.isfinite(probabilities), axis=1)):
            continue

        budget = min(batch_size, len(books) ** dimensions)
        side = isqrt(budget) if dimensions == 2 else round(budget ** (1 / 3))
        while side ** dimensions > budget:
            side -= 1
        ranges = range(0, len(books), side)
        for offsets in product(ranges, repeat=dimensions):
            blocks = []
            for axis, offset in enumerate(offsets):
                shape = [1] * dimensions
                shape[axis] = -1
                blocks.append(probabilities[axis, offset:offset + side].reshape(shape))
            sums = blocks[0] + blocks[1]
            if dimensions == 3:
                sums = sums + blocks[2]
            # Include a float64 error band, then confirm using Decimal below.
            for indices in zip(*np.nonzero(sums < threshold)):
                legs = tuple(
                    lookup[(axis, int(index) + offsets[axis])]
                    for axis, index in enumerate(indices)
                )
                with localcontext(Context(prec=50)):
                    implied_sum = sum(Decimal(1) / leg.decimal_odds for leg in legs)
                    if implied_sum < 1 - ARB_TOLERANCE:
                        candidates.append(Candidate(market=market, legs=legs, implied_sum=implied_sum))
    return tuple(sorted(candidates, key=candidate_order))
