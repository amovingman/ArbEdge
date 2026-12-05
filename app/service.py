"""Current opportunity views rebuilt from durable stream state."""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Context

from app.cache import RedisCache
from app.detection import scan
from app.staking import StakePlan, StakeRequest, allocate
from app.storage import PostgresStore, StoredFrame


def frame_metadata(frame: StoredFrame, now: datetime) -> dict:
    age = max(0, (now - frame.received_at).total_seconds())
    return {
        "id": frame.source, "label": frame.label, "mode": frame.mode, "cursor": frame.cursor,
        "last_received_at": frame.received_at.isoformat(),
        "logical_time": (frame.clock_at + timedelta(seconds=age)).isoformat(),
        "age_seconds": round(age, 1),
        "freshness": "stale" if age > frame.checkpoint.max_age_seconds else "fresh",
        "max_age_seconds": frame.checkpoint.max_age_seconds,
    }


def build_view(frame: StoredFrame, now: datetime, *, preview_terms: dict | None = None) -> dict:
    opportunities = []
    terms = preview_terms if preview_terms is not None else frame.paper_config.books if frame.paper_config else {}
    for rank, candidate in enumerate(scan(
        frame.snapshot, at=frame.snapshot.captured_at,
        max_age=timedelta(seconds=frame.checkpoint.max_age_seconds),
    )):
        identity = candidate.market.model_dump_json() + repr(tuple(
            leg.sportsbook_id for leg in candidate.legs
        ))
        try:
            preview = allocate(candidate, StakeRequest(budget="100", books=terms))
        except ValueError:
            preview = StakePlan(
                candidate=candidate, status="solver_error",
                reason="Stake preview is unavailable for this solver numeric range",
            )
        details = preview.model_dump(mode="json", exclude={"candidate"})
        opportunities.append({
            **candidate.model_dump(mode="json"),
            "event_name": (f"{frame.snapshot.events[candidate.market.event_id].home_team} vs "
                           f"{frame.snapshot.events[candidate.market.event_id].away_team}"
                           if candidate.market.event_id in frame.snapshot.events else None),
            "event_start": (frame.snapshot.events[candidate.market.event_id].commence_time.isoformat()
                            if candidate.market.event_id in frame.snapshot.events else None),
            "sportsbook_names": frame.snapshot.book_names,
            "id": hashlib.sha256(identity.encode()).hexdigest()[:24], "rank": rank,
            "theoretical_return": str(candidate.theoretical_return),
            "return_percent": str(candidate.theoretical_return.scaleb(2, context=Context(prec=50))),
            "preview": details, "preview_budget": "100",
        })
    return {
        "view_schema": 3, "sequence": frame.sequence, "source": frame_metadata(frame, now),
        "server_time": now.isoformat(), "quote_count": len(frame.snapshot.quotes),
        "book_count": len({quote.sportsbook_id for quote in frame.snapshot.quotes}),
        "quotes": frame.snapshot.model_dump(mode="json"),
        "opportunities": opportunities,
        "paper_allocation": frame.paper_result.model_dump(mode="json") if frame.paper_result else None,
    }


class OpportunityService:
    def __init__(
        self, store: PostgresStore, cache: RedisCache, *, source: str = "odds-api-nba-us", runtime_metadata: dict | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.store = store
        self.cache = cache
        self.source = source
        self.clock = clock
        self.runtime_metadata = runtime_metadata or {}

    def current(self) -> dict:
        now = self.clock()
        frame = self.store.expire(self.source, now=now)
        if frame is None:
            return {
                "sequence": 0, "source": {
                    "id": self.source, "mode": "recorded", "label": "Waiting for the worker",
                    **self.runtime_metadata,
                    "freshness": "waiting", "age_seconds": None, "cursor": None,
                    "last_received_at": None, "logical_time": None, "max_age_seconds": 60,
                },
                "server_time": now.isoformat(), "quote_count": 0, "book_count": 0, "quotes": None,
                "opportunities": [], "paper_allocation": None,
            }
        view = self.cache.read(self.source, frame.sequence)
        if view is None or view.get("view_schema") != 3:
            view = build_view(frame, now)
            self.cache.write(self.source, view)
        view["source"] = {**self.runtime_metadata, **frame_metadata(frame, now)}
        view["server_time"] = now.isoformat()
        return view

    def history(self, *, limit: int, before: int | None) -> dict:
        frames = self.store.history(self.source, limit=limit, before=before)
        rows = []
        for frame in frames:
            opportunities = scan(
                frame.snapshot, at=frame.snapshot.captured_at,
                max_age=timedelta(seconds=frame.checkpoint.max_age_seconds),
            )
            rows.append({
                "sequence": frame.sequence, "cursor": frame.cursor,
                "as_of": frame.snapshot.captured_at.isoformat(),
                "quote_count": len(frame.snapshot.quotes),
                "opportunity_count": len(opportunities),
                "paper_new_exposure": str(frame.paper_result.new_exposure) if frame.paper_result else "0",
            })
        return {"source": self.source, "entries": rows, "next_before": rows[-1]["sequence"] if rows else None}
