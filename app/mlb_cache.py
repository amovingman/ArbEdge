"""Build a chronological, price-only opportunity cache from the audited tick replay."""

import argparse
import gzip
import hashlib
import json
import sqlite3
from collections import Counter
from datetime import timedelta
from pathlib import Path

from app.detection import scan
from app.mlb_history import ROOT, load_preparation, protocol, replay


def build(cache: Path, output: Path, *, progress=False) -> dict:
    preparation = load_preparation(cache)
    settings = protocol()
    diagnostics = Counter()
    temporary = cache / "candidate-sort.sqlite"
    temporary.unlink(missing_ok=True)
    unique_events, books = set(), set()
    totals = Counter()
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with sqlite3.connect(temporary) as connection:
            connection.execute("CREATE TABLE frames (at TEXT, event TEXT, digest TEXT, PRIMARY KEY(at,event))")
            connection.execute("CREATE TABLE candidates (at TEXT, event TEXT, payload TEXT, PRIMARY KEY(at,event))")
            for snapshot in replay(cache, preparation, diagnostics=diagnostics):
                event = next(iter(snapshot.events))
                at = snapshot.captured_at.isoformat()
                digest = hashlib.sha256(snapshot.model_dump_json().encode()).hexdigest()
                previous = connection.execute("SELECT digest FROM frames WHERE at=? AND event=?", (at, event)).fetchone()
                if previous:
                    if previous[0] != digest:
                        raise ValueError("Conflicting replay frames for one event and time")
                    totals["duplicate_replay_frames"] += 1
                    continue
                connection.execute("INSERT INTO frames VALUES (?,?,?)", (at, event, digest))
                unique_events.add(event)
                books.update(q.sportsbook_id for q in snapshot.quotes)
                totals["unique_event_frames"] += 1
                totals["unique_market_frames"] += len({q.market for q in snapshot.quotes})
                candidates = tuple(c for c in scan(snapshot, at=snapshot.captured_at,
                                                  max_age=timedelta(seconds=settings["freshness_seconds"]))
                                   if len({leg.sportsbook_id for leg in c.legs}) >= 2)
                if candidates:
                    record = {"at": at, "event_id": event,
                              "slot": int(snapshot.captured_at.timestamp()) // settings["replay_step_seconds"],
                              "candidates": [c.model_dump(mode="json") for c in candidates]}
                    connection.execute("INSERT INTO candidates VALUES (?,?,?)", (at, event, json.dumps(record, separators=(",", ":"))))
                    totals["candidate_event_frames"] += 1
                    totals["candidate_assignments"] += len(candidates)
                if progress and totals["unique_event_frames"] % 2000 == 0:
                    print(f"Audited {totals['unique_event_frames']} event frames", flush=True)
            with output.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed:
                for (payload,) in connection.execute("SELECT payload FROM candidates ORDER BY at,event"):
                    compressed.write(payload.encode() + b"\n")
    finally:
        temporary.unlink(missing_ok=True)
    result = {
        "schema_version": 1, "counts": dict(totals), "diagnostics": dict(diagnostics),
        "games_with_usable_price_frames": len(unique_events), "books_observed": sorted(books),
        "matched_regular_games": preparation["matched_regular_games"],
        "source_counts": preparation["counts"], "matching_exclusions": preparation["matching_exclusions"],
        "result_exclusions": preparation["result_exclusions"],
        "candidate_cache_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "preparation_sha256": hashlib.sha256((cache / "preparation.json").read_bytes()).hexdigest(),
        "protocol_sha256": hashlib.sha256((ROOT / "selection-protocol.json").read_bytes()).hexdigest(),
        "replay_source_sha256": preparation["preparation_source_sha256"],
        "cache_builder_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "period": "June 30–August 7, 2026 source game dates",
        "unit_warning": "These minute-grid frames are derived evaluations carrying original ticks for at most 120 seconds, not new independent historical observations.",
        "price_only_cache": "No scores, closing lines or future prices are used for candidate construction.",
    }
    output.with_suffix(".meta.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def records(path: Path):
    metadata = json.loads(path.with_suffix(".meta.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != metadata["candidate_cache_sha256"]:
        raise ValueError("Opportunity cache hash mismatch")
    with gzip.open(path, "rt") as stream:
        yield from (json.loads(line) for line in stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "cache")
    parser.add_argument("--output", type=Path, default=ROOT / "cache/opportunities.jsonl.gz")
    parser.add_argument("--audit-output", type=Path, default=Path("artifacts/milestone-8/data-audit.json"))
    args = parser.parse_args()
    result = build(args.cache, args.output, progress=True)
    args.audit_output.parent.mkdir(parents=True, exist_ok=True)
    args.audit_output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("counts", "games_with_usable_price_frames", "books_observed")}))


if __name__ == "__main__":
    main()
