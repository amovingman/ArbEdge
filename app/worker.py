"""Durable replay or optional provider polling worker."""

import argparse
import os
import time
from datetime import timedelta
from pathlib import Path

import httpx
import psycopg

from app.bankroll import PaperConfig
from app.cache import RedisCache
from app.feed import live_config_path, source_name
from app.ingestion import CurrentOdds, QuotaExhausted, poll_once
from app.service import OpportunityService
from app.sources import LiveConfig, OddsAPISource, RecordedSource
from app.storage import PostgresStore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("historical", "recorded", "live"), default=os.environ.get("ARBEDGE_FEED_MODE", "historical"))
    parser.add_argument("--paths", type=Path, nargs="*", default=[])
    parser.add_argument("--live-config", type=Path, default=live_config_path())
    parser.add_argument("--paper-config", type=Path)
    parser.add_argument("--interval", type=float, default=float(os.environ.get("ARBEDGE_POLL_INTERVAL", "60")))
    parser.add_argument("--max-age", type=int, default=int(os.environ.get("ARBEDGE_MAX_AGE", "120")))
    args = parser.parse_args()
    if args.mode == "historical":
        print("Historical viewer uses the local archive; provider polling is disabled.", flush=True)
        while True:
            time.sleep(60)
    if args.interval <= 0 or args.max_age < 0:
        parser.error("Interval must be positive and maximum age nonnegative")
    if args.mode == "recorded" and not args.paths:
        parser.error("Recorded mode requires --paths")
    if args.mode == "live" and args.live_config is None:
        parser.error("Live mode requires --live-config")
    store = PostgresStore(os.environ["DATABASE_URL"])
    stream_name = source_name()
    cache = RedisCache(os.environ.get("REDIS_URL", "redis://localhost:6379"))
    service = OpportunityService(store, cache, source=stream_name)
    paper = PaperConfig.model_validate_json(args.paper_config.read_text()) if args.paper_config else None
    max_age = timedelta(seconds=args.max_age)
    with httpx.Client() as client:
        provider = None
        if args.mode == "live" and os.environ.get("ODDS_API_KEY", "").strip():
            provider = OddsAPISource(
                LiveConfig.model_validate_json(args.live_config.read_text()),
                api_key=os.environ.get("ODDS_API_KEY", ""), client=client,
            )
        paused = False
        while True:
            if args.mode == "live" and provider is None:
                print("Waiting for ODDS_API_KEY. Add it to .env and recreate the API and worker.", flush=True)
                time.sleep(args.interval)
                continue
            if paused:
                time.sleep(args.interval)
                continue
            try:
                store.initialize()
                previous = store.read(stream_name)
                cursor = previous.cursor + 1 if previous else 0
                if args.mode == "recorded" and cursor >= len(args.paths):
                    return
                if args.mode == "recorded":
                    snapshot = RecordedSource([args.paths[cursor]]).fetch()
                    label = "Recorded snapshots"
                else:
                    state = CurrentOdds.restore(previous.checkpoint) if previous else CurrentOdds(max_age=max_age)
                    snapshot = poll_once(provider, state)
                    label = "The Odds API · configured pregame markets"
                frame = store.publish(
                    stream_name, snapshot, cursor=cursor, label=label,
                    mode="live" if provider else "recorded", max_age=max_age,
                    paper_config=paper,
                )
                service.current()
                print(f"Published {stream_name} revision {frame.sequence}, cursor {frame.cursor}", flush=True)
                if provider and provider.quota.get("x-requests-remaining") == "0":
                    paused = True
                    print("Provider quota exhausted; polling paused until worker restart.", flush=True)
            except QuotaExhausted:
                paused = True
                print("Provider quota exhausted; polling paused until worker restart.", flush=True)
            except (psycopg.Error, httpx.HTTPError, ValueError, RuntimeError) as exc:
                print(f"Worker retry after {type(exc).__name__}", flush=True)
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
