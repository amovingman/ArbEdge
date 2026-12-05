"""Command-line entry point for recorded replay and optional live polling."""

import argparse
import os
import time
from datetime import timedelta
from pathlib import Path

import httpx

from app.ingestion import CurrentOdds, poll_once, snapshot_summary
from app.sources import LiveConfig, OddsAPISource, RecordedSource


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-config", type=Path, help="Paper bankroll and sportsbook terms")
    parser.add_argument("--scan", action="store_true", help="Include ranked arbitrage candidates")
    parser.add_argument("--batch-size", type=int, default=32768)
    parser.add_argument("--max-age-seconds", type=int, default=60)
    subparsers = parser.add_subparsers(dest="mode", required=True)
    replay = subparsers.add_parser("replay")
    replay.add_argument("paths", type=Path, nargs="+")
    live = subparsers.add_parser("live")
    live.add_argument("config", type=Path)
    live.add_argument("--polls", type=int, default=1)
    live.add_argument("--interval-seconds", type=int, default=10)
    args = parser.parse_args()
    if args.max_age_seconds < 0:
        parser.error("Maximum age must be nonnegative")
    if args.batch_size < 1:
        parser.error("Batch size must be positive")
    state = CurrentOdds(max_age=timedelta(seconds=args.max_age_seconds))
    try:
        paper_session = None
        if args.paper_config is not None:
            from app.bankroll import PaperConfig, PaperSession

            paper_session = PaperSession(PaperConfig.model_validate_json(args.paper_config.read_text()))
        if args.mode == "replay":
            source = RecordedSource(args.paths)
            for _ in args.paths:
                snapshot = source.fetch()
                state.ingest(snapshot, at=snapshot.captured_at)
                print(snapshot_summary(
                    state.snapshot(at=snapshot.captured_at), include_candidates=args.scan,
                    batch_size=args.batch_size, max_age=state.max_age, paper_session=paper_session,
                ), flush=True)
        else:
            if args.polls < 1 or args.interval_seconds < 1:
                parser.error("Poll count and interval must be positive")
            config = LiveConfig.model_validate_json(args.config.read_text())
            api_key = os.environ.get("ODDS_API_KEY", "")
            with httpx.Client() as client:
                provider = OddsAPISource(config, api_key=api_key, client=client)
                for index in range(args.polls):
                    print(snapshot_summary(
                        poll_once(provider, state), include_candidates=args.scan,
                        batch_size=args.batch_size, max_age=state.max_age, paper_session=paper_session,
                    ), flush=True)
                    if provider.quota.get("x-requests-remaining") == "0":
                        break
                    if index + 1 < args.polls:
                        time.sleep(args.interval_seconds)
    except (ValueError, OSError, RuntimeError, httpx.HTTPError) as exc:
        parser.exit(1, f"Ingestion failed: {exc}\n")


if __name__ == "__main__":
    main()
