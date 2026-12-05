"""Candidate contracts and deterministic ranking shared with the scalar oracle."""

from decimal import Decimal

from app.schemas import Contract, MarketKey, Quote

ARB_TOLERANCE = Decimal("1e-12")


class Candidate(Contract):
    market: MarketKey
    legs: tuple[Quote, ...]
    implied_sum: Decimal


def candidate_order(candidate: Candidate) -> tuple:
    return (
        candidate.implied_sum,
        candidate.market.model_dump_json(),
        tuple(leg.sportsbook_id for leg in candidate.legs),
    )
