"""Read-only inspection of the attributed archive at explicit historical clock ticks."""

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.backtest import DATA, ReplayConfig, load_board
from app.ingestion import CurrentOdds
from app.schemas import EventInfo, Snapshot
from app.service import build_view
from app.storage import StoredFrame

BOOK_NAMES = {
    "betrivers": "BetRivers", "bovada": "Bovada", "caesars": "Caesars",
    "circa": "Circa", "draftkings": "DraftKings", "fanduel": "FanDuel",
    "hardrock": "Hard Rock", "pinnacle": "Pinnacle", "skybet": "Sky Bet",
    "sportzino": "Sportzino", "thescorebet": "theScore Bet",
}


class HistoricalService:
    """Immutable per-step views; seeking in one browser cannot move another's clock."""

    def __init__(self, path: Path = DATA):
        provenance = json.loads((path.parent / "provenance.json").read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest() != provenance["sha256"]:
            raise ValueError("Historical input hash does not match provenance")
        self.quotes, starts, self.selection = load_board(path)
        rows = pd.read_csv(path, dtype=str, keep_default_na=False)
        self.events = {}
        for event_id, start in starts.items():
            row = rows[rows.event_id == event_id].iloc[0]
            self.events[event_id] = EventInfo(
                home_team=row.home_team, away_team=row.away_team, commence_time=start,
            )
        self.config = ReplayConfig()
        first = pd.Timestamp(min(q.observed_at for q in self.quotes)).floor("60s").to_pydatetime()
        last = (pd.Timestamp(max(q.observed_at for q in self.quotes) + timedelta(seconds=120))
                .ceil("60s").to_pydatetime() + timedelta(seconds=60))
        self.times = tuple(first + timedelta(seconds=60 * i)
                           for i in range(int((last - first).total_seconds() // 60) + 1))
        # Open at the fullest observed board, keeping the original availability timestamps.
        self.default_step = max(range(len(self.times)), key=lambda i: len(self._snapshot(i).quotes))
        self.source = "sharpapi-historical-v1"
        self._view = lru_cache(maxsize=32)(self._build_view)

    def _snapshot(self, step: int) -> Snapshot:
        at = self.times[step]
        snapshot = Snapshot(
            schema_version=1, snapshot_id=f"archive-{step}", captured_at=at,
            quotes=tuple(q for q in self.quotes if q.observed_at <= at),
            events=self.events, book_names=BOOK_NAMES,
        )
        state = CurrentOdds(max_age=timedelta(seconds=self.config.freshness_seconds))
        state.ingest(snapshot, at=at)
        return state.snapshot(at=at)

    def _build_view(self, step: int) -> dict:
        snapshot = self._snapshot(step)
        state = CurrentOdds(max_age=timedelta(seconds=self.config.freshness_seconds))
        state.ingest(snapshot, at=snapshot.captured_at)
        frame = StoredFrame(
            source=self.source, mode="recorded", label="SharpAPI historical archive",
            sequence=step + 1, snapshot=snapshot, checkpoint=state.checkpoint(),
            clock_at=snapshot.captured_at, received_at=snapshot.captured_at, cursor=step,
        )
        view = build_view(frame, snapshot.captured_at, preview_terms={
            book: self.config.terms for book in BOOK_NAMES
        })
        view["source"].update({
            "mode": "historical", "configured": True, "clock_running": False,
            "freshness": "historical", "label": "SharpAPI · recorded July 13, 2026",
        })
        view["archive"] = {
            "step": step, "total_steps": len(self.times),
            "times": [at.isoformat() for at in self.times],
            "dataset_books": len({q.sportsbook_id for q in self.quotes}),
            "dataset_quotes": len(self.quotes), "dataset_markets": len(self.events),
            "attribution": "Odds data from SharpAPI (sharpapi.io), 2026. CC BY 4.0.",
        }
        return view

    def current(self, step: int | None = None) -> dict:
        step = self.default_step if step is None else step
        if not 0 <= step < len(self.times):
            raise ValueError("Historical step is outside the archive")
        view = copy.deepcopy(self._view(step))
        view["server_time"] = datetime.now(UTC).isoformat()
        return view

    def history(self, *, limit: int, before: int | None) -> dict:
        indices = [i for i in reversed(range(len(self.times))) if before is None or i + 1 < before]
        entries = []
        for step in indices[:limit]:
            view = self._view(step)
            entries.append({
                "sequence": step + 1, "cursor": step, "as_of": self.times[step].isoformat(),
                "quote_count": view["quote_count"], "opportunity_count": len(view["opportunities"]),
                "paper_new_exposure": "0",
            })
        return {"source": self.source, "entries": entries,
                "next_before": entries[-1]["sequence"] if entries else None}
