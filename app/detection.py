"""Bounded NumPy enumeration of two-way and three-way book combinations."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Context, Decimal, localcontext
from itertools import product
from math import isqrt

import numpy as np

from app.candidates import ARB_TOLERANCE, Candidate, candidate_order
from app.odds import eligible_quotes
from app.schemas import MarketKey, Quote, Snapshot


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
    seen = set()
    for quote in snapshot.quotes:
        identity = (quote.market, quote.sportsbook_id, quote.outcome_id)
        if identity in seen:
            raise ValueError("Duplicate quote identity in snapshot")
        seen.add(identity)

    groups: dict[MarketKey, list[Quote]] = defaultdict(list)
    for quote in quotes:
        if quote.observed_at <= snapshot.captured_at:
            groups[quote.market].append(quote)
    candidates: list[Candidate] = []
    with localcontext(Context(prec=50)):
        threshold = float(1 - ARB_TOLERANCE) + 8 * np.finfo(np.float64).eps
    for group in groups.values():
        # A stable representative also handles equivalent Decimal line encodings.
        group.sort(key=lambda quote: quote.model_dump_json())
        market = group[0].market
        books = sorted({quote.sportsbook_id for quote in group})
        book_indices = {book: index for index, book in enumerate(books)}
        outcome_indices = {outcome: index for index, outcome in enumerate(market.outcome_ids)}
        dimensions = len(market.outcome_ids)
        probabilities = np.full((dimensions, len(books)), np.inf)
        lookup: dict[tuple[int, int], Quote] = {}
        for quote in group:
            index = (outcome_indices[quote.outcome_id], book_indices[quote.sportsbook_id])
            probabilities[index] = float(quote.implied_probability)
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
