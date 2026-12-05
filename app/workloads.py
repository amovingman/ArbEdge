"""Versioned, seeded synthetic scan workloads; no real bookmaker prices."""

import hashlib
import json
import random
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from app.schemas import MarketKey, Quote, Snapshot

WORKLOAD_VERSION = 1
SEED = 20261204
AT = datetime(2026, 1, 1, tzinfo=UTC)


def workload(*, sparse: bool = False, groups: int = 1000) -> Snapshot:
    if groups < 2 or groups % 2:
        raise ValueError("An even number of at least two groups is required")
    rng = random.Random(SEED)
    missing_rng = random.Random(SEED + 1)
    quotes = []
    for number in range(groups):
        dimensions = 2 if number < groups // 2 else 3
        outcomes = tuple(f"outcome-{axis}" for axis in range(dimensions))
        market = MarketKey(
            event_id=f"sim-{number:04d}", market_type="moneyline", period="full_game",
            settlement_rules="synthetic_exhaustive", outcome_ids=outcomes,
        )
        weights = [rng.uniform(0.25, 0.75) for _ in outcomes]
        fair = [weight / sum(weights) for weight in weights]
        for book in range(15):
            perturbed = [p * rng.uniform(0.97, 1.03) for p in fair]
            overround = rng.uniform(1.02, 1.08)
            for axis, outcome in enumerate(outcomes):
                p = perturbed[axis] / sum(perturbed) * overround
                # Five percent of markets contain an explicit cross-book dislocation.
                if number % 20 == 0 and book == axis:
                    p = fair[axis] * 0.98
                # All 15 books remain represented, with nonuniform missing outcomes.
                missing = sparse and axis != book % dimensions and missing_rng.random() < 0.65
                if missing:
                    continue
                price = Decimal(f"{1 / p:.6f}")
                quotes.append(Quote(
                    market=market, sportsbook_id=f"sim-book-{book:02d}", outcome_id=outcome,
                    decimal_odds=price, source_price=str(price), source_format="decimal",
                    quoted_at=AT, observed_at=AT,
                ))
    rng.shuffle(quotes)
    return Snapshot(
        schema_version=1, snapshot_id=f"benchmark-v{WORKLOAD_VERSION}-{'sparse' if sparse else 'dense'}",
        captured_at=AT, quotes=tuple(quotes),
    )


def coverage(snapshot: Snapshot) -> dict:
    markets = defaultdict(lambda: defaultdict(set))
    for quote in snapshot.quotes:
        markets[quote.market][quote.outcome_id].add(quote.sportsbook_id)
    per_market = []
    for market, outcomes in sorted(markets.items(), key=lambda pair: pair[0].event_id):
        counts = [len(outcomes[outcome]) for outcome in market.outcome_ids]
        combinations = 1
        for count in counts:
            combinations *= count
        per_market.append({
            "event_id": market.event_id, "outcomes": len(market.outcome_ids),
            "books": len(set().union(*outcomes.values())), "quotes": sum(counts),
            "available_combinations": combinations,
        })
    return {
        "markets": len(markets), "two_way_markets": sum(r["outcomes"] == 2 for r in per_market),
        "three_way_markets": sum(r["outcomes"] == 3 for r in per_market),
        "sportsbooks": len({q.sportsbook_id for q in snapshot.quotes}),
        "quotes": len(snapshot.quotes),
        "available_combinations": sum(r["available_combinations"] for r in per_market),
        "per_market": per_market,
    }


def fixture_hash(snapshot: Snapshot) -> str:
    return hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest()


def manifest() -> dict:
    return {
        "version": WORKLOAD_VERSION, "seed": SEED, "license": "CC0-1.0 (original synthetic data)",
        "workloads": {
            name: {"sha256": fixture_hash(s := workload(sparse=sparse)), **coverage(s)}
            for name, sparse in (("dense", False), ("sparse", True))
        },
    }


if __name__ == "__main__":
    print(json.dumps(manifest(), indent=2))
