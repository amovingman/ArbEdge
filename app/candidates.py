"""Candidate contracts and deterministic ranking shared with the scalar oracle."""

from decimal import Context, Decimal, localcontext

from app.schemas import Contract, MarketKey, Quote

ARB_TOLERANCE = Decimal("1e-12")


class Candidate(Contract):
    market: MarketKey
    legs: tuple[Quote, ...]
    implied_sum: Decimal

    @property
    def theoretical_return(self) -> Decimal:
        with localcontext(Context(prec=50)):
            return Decimal(1) / self.implied_sum - 1


def candidate_order(candidate: Candidate) -> tuple:
    return (
        candidate.implied_sum,
        candidate.market.model_dump_json(),
        tuple(leg.sportsbook_id for leg in candidate.legs),
    )
