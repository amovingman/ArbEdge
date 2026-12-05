"""Replay unused earlier pregame quotes under the frozen retrospective protocol."""

import argparse
import gzip
import hashlib
import json
import sqlite3
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from app.detection import scan
from app.history_data import verify
from app.mlb_experiment import digest
from app.mlb_history import (
    BOOKS,
    COLUMNS,
    ROOT,
    event_packets,
    load_preparation,
    settlements,
    source_manifest,
)

PLAN = ROOT / "expanded-protocol.json"
BUNDLE = ROOT / "expanded-evaluation.json.gz"


def settings():
    return json.loads(PLAN.read_text())


def cache_candidates(packets, output: Path, plan: dict) -> dict:
    counts = Counter()
    events, books = set(), set()
    temporary = ROOT / "cache/expanded-sort.sqlite"
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.unlink(missing_ok=True)
    try:
        with sqlite3.connect(temporary) as database:
            database.execute("CREATE TABLE frames (at TEXT,event TEXT,digest TEXT,PRIMARY KEY(at,event))")
            database.execute("CREATE TABLE positives (at TEXT,event TEXT,payload TEXT,PRIMARY KEY(at,event))")
            for snapshot in packets:
                at, event = snapshot.captured_at.isoformat(), next(iter(snapshot.events))
                fingerprint = hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest()
                previous = database.execute("SELECT digest FROM frames WHERE at=? AND event=?", (at, event)).fetchone()
                if previous:
                    if previous[0] != fingerprint:
                        raise ValueError("Conflicting expanded frame")
                    counts["duplicate_frames"] += 1
                    continue
                database.execute("INSERT INTO frames VALUES (?,?,?)", (at, event, fingerprint))
                events.add(event)
                books.update(quote.sportsbook_id for quote in snapshot.quotes)
                counts["event_frames"] += 1
                counts["market_frames"] += len({quote.market for quote in snapshot.quotes})
                candidates = [candidate.model_dump(mode="json") for candidate in scan(
                    snapshot, at=snapshot.captured_at, max_age=timedelta(seconds=plan["freshness_seconds"]))
                    if len({leg.sportsbook_id for leg in candidate.legs}) >= 2]
                if candidates:
                    row = {"at": at, "event_id": event,
                           "slot": int(snapshot.captured_at.timestamp()) // plan["replay_step_seconds"],
                           "candidates": candidates}
                    database.execute("INSERT INTO positives VALUES (?,?,?)", (at, event, json.dumps(row)))
                    counts["candidate_frames"] += 1
                    counts["candidate_assignments"] += len(candidates)
            records = [json.loads(row[0]) for row in database.execute("SELECT payload FROM positives ORDER BY at,event")]
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("wb") as stream, gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as compressed:
                compressed.write(json.dumps(records, separators=(",", ":")).encode())
        return {"counts": dict(counts), "games_with_usable_prices": len(events), "books": sorted(books)}
    finally:
        temporary.unlink(missing_ok=True)


def build():
    plan, preparation = settings(), load_preparation(ROOT / "cache")
    verify(ROOT / "raw", info=source_manifest())
    counts, diagnostics = Counter(), Counter()

    def packets():
        for file in source_manifest()["files"]:
            if not file["name"].endswith(".parquet"):
                continue
            frame = pq.read_table(ROOT / "raw" / file["name"], columns=COLUMNS, filters=[
                ("book", "in", BOOKS), ("market", "in", ("moneyline", "total runs")),
            ]).to_pandas()
            counts["selected_full_game_ticks"] += len(frame)
            frame["ts"], frame["start_time"] = pd.to_datetime(frame.ts, utc=True), pd.to_datetime(frame.start_time, utc=True)
            age = frame.start_time - frame.ts
            frame = frame[(age > pd.Timedelta(0)) & (age <= pd.Timedelta(seconds=plan["entry_window_seconds"] + plan["freshness_seconds"]))]
            counts["ticks_in_expanded_window_and_warmup"] += len(frame)
            mapping = preparation["source_to_official_game"]
            frame = frame[frame.game_id.isin(mapping)]
            for source_id, ticks in frame.groupby("game_id", sort=True):
                event = mapping[source_id]
                game = preparation["games"][event]
                ticks = ticks[ticks.ts < pd.Timestamp(game["first_pitch"])]
                if len(ticks):
                    yield from event_packets(ticks, event, game, plan, diagnostics)
            print(f"Expanded replay: {file['name']}", flush=True)

    candidate_path = ROOT / "cache/expanded-candidates.json.gz"
    audit = cache_candidates(packets(), candidate_path, plan)
    audit.update(source_counts=dict(counts), diagnostics=dict(diagnostics), matched_games=len(preparation["games"]),
                 protocol_sha256=digest(PLAN), source_manifest_sha256=digest(ROOT / "manifest.json"),
                 preparation_sha256=digest(ROOT / "cache/preparation.json"),
                 source_sha256=digest(Path(__file__)), replay_source_sha256=digest(Path(event_packets.__code__.co_filename)))
    with gzip.open(candidate_path, "rt") as stream:
        records = json.load(stream)
    bundle = {"schema_version": 1, "audit": audit, "records": records,
              "settlements": {key: value.model_dump(mode="json") for key, value in settlements(preparation).items()},
              "attribution": "SmartStake MLB Mainline Odds (2026), CC BY 4.0. Official MLB final scores/timing, pinned in manifest.json.",
              "warning": "Retrospective expanded inputs on already-inspected games; not a fresh holdout. Scores are settlement-only."}
    with BUNDLE.open("wb") as stream, gzip.GzipFile(fileobj=stream, mode="wb", mtime=0) as compressed:
        compressed.write(json.dumps(bundle, separators=(",", ":")).encode())
    audit["bundle_sha256"] = digest(BUNDLE)
    output = Path("artifacts/milestone-9/expanded-audit.json")
    output.write_text(json.dumps(audit, indent=2) + "\n")
    print(json.dumps(audit))


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    build()


if __name__ == "__main__":
    main()
