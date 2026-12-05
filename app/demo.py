"""Original synthetic replay data for the credential-free dashboard demo."""

from datetime import datetime
from decimal import Decimal

from app.schemas import MarketKey, Quote, Snapshot

EVENTS = (
    ("Northbridge-vs-Lakeside", ("2.08", "2.02")),
    ("Eastport-vs-Hillcrest", ("3.25", "3.15", "3.20")),
    ("Redwood-vs-Coastline", ("1.95", "2.14")),
    ("Kingswell-vs-Fairhaven", ("3.08", "3.06", "3.12")),
    ("Westfield-vs-Meadowpark", ("2.12", "1.98")),
    ("Summit-vs-Harbor", ("2.05", "2.05")),
)
BOOKS = ("Atlas", "Cedar", "Meridian", "Juniper", "Beacon")


def demo_snapshot(cursor: int, at: datetime) -> Snapshot:
    quotes = []
    for event_index, (event, prices) in enumerate(EVENTS):
        if cursor % 5 == 4 and event_index >= 4:
            continue
        outcomes = ("home", "away") if len(prices) == 2 else ("home", "draw", "away")
        market = MarketKey(
            event_id=event, market_type="moneyline",
            period="full_game" if len(prices) == 2 else "regulation",
            settlement_rules="includes_overtime" if len(prices) == 2 else "regulation_only",
            outcome_ids=outcomes,
        )
        for index, (outcome, price) in enumerate(zip(outcomes, prices)):
            value = str(Decimal(price) + Decimal(cursor % 3) / 100)
            quotes.append(Quote(
                market=market, sportsbook_id=BOOKS[(event_index + index) % len(BOOKS)],
                outcome_id=outcome, decimal_odds=value, source_price=value, source_format="decimal",
                quoted_at=at, observed_at=at,
            ))
    return Snapshot(
        schema_version=1, snapshot_id=f"demo-{cursor}-{at.isoformat()}",
        captured_at=at, quotes=quotes,
    )
