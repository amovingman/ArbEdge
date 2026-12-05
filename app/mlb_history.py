"""Audited MLB tick replay with original quote clocks and unavailable-state updates."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from app.history_data import fetch, verify
from app.odds import normalize_price
from app.roi import Settlement
from app.schemas import EventInfo, MarketKey, Quote, Snapshot

ROOT = Path("data/historical/smartstake")
BOOKS = (
    "pinnacle", "fanduel", "draftkings", "fanatics", "betmgm", "betonline", "caesars",
    "bovada", "betrivers", "bally_bet", "hard_rock", "mybookie", "bet365", "circa", "thescore",
)
COLUMNS = ["game_id", "start_time", "home_team", "away_team", "market", "line", "side",
           "book", "ts", "odds", "is_suspended", "is_alt", "is_deleted", "max_bet_size"]


def source_manifest() -> dict:
    return json.loads((ROOT / "manifest.json").read_text())


def protocol() -> dict:
    return json.loads((ROOT / "selection-protocol.json").read_text())


def team_key(name: str) -> str:
    key = re.sub("[^a-z0-9]", "", name.casefold())
    return {"oaklandathletics": "athletics"}.get(key, key)


def official_games(path: Path, grace: int) -> tuple[dict, dict]:
    source = json.loads(path.read_text())
    accepted = {}
    rejected = Counter()
    for day in source["dates"]:
        for game in day["games"]:
            info = game.get("gameInfo", {})
            if game.get("gameType") != "R" or game["status"].get("abstractGameState") != "Final":
                rejected["not_final_regular_season"] += 1
                continue
            home, away = game["teams"]["home"], game["teams"]["away"]
            if (
                not info.get("firstPitch") or not info.get("gameDurationMinutes")
                or not isinstance(home.get("score"), int) or not isinstance(away.get("score"), int)
                or home["score"] == away["score"]
                or info["gameDurationMinutes"] <= 0 or info.get("delayDurationMinutes", 0) < 0
            ):
                rejected["missing_or_ambiguous_score_or_timing"] += 1
                continue
            start = pd.Timestamp(info["firstPitch"])
            end = start + timedelta(minutes=info["gameDurationMinutes"] + info.get("delayDurationMinutes", 0), seconds=grace)
            key = f"mlb-{game['gamePk']}"
            if key in accepted:
                rejected["duplicate_official_game_id"] += 1
                continue
            accepted[key] = {
                "home": home["team"]["name"], "away": away["team"]["name"],
                "scheduled_at": pd.Timestamp(game["gameDate"]).isoformat(),
                "first_pitch": start.isoformat(), "settled_at": end.isoformat(),
                "home_score": home["score"], "away_score": away["score"],
            }
    return accepted, dict(rejected)


def match_events(metadata: pd.DataFrame, games: dict) -> tuple[dict, dict]:
    mapping, reasons = {}, Counter()
    by_teams = {}
    for key, game in games.items():
        by_teams.setdefault((team_key(game["home"]), team_key(game["away"])), []).append((key, game))
    for source_id, rows in metadata.groupby("game_id", sort=True):
        identities = {(team_key(row.home_team), team_key(row.away_team)) for row in rows.itertuples()}
        if len(identities) != 1:
            reasons["conflicting_source_team_identity"] += 1
            continue
        candidates = []
        for key, game in by_teams.get(next(iter(identities)), []):
            if min(abs((pd.Timestamp(start) - pd.Timestamp(game["scheduled_at"])).total_seconds())
                   for start in rows.start_time) <= 1800:
                candidates.append(key)
        if len(candidates) != 1:
            reasons["no_unique_official_match_within_30_minutes"] += 1
            continue
        mapping[source_id] = candidates[0]
    aliases = Counter(mapping.values())
    ambiguous = {key for key, count in aliases.items() if count > 1}
    reasons["duplicate_provider_id_for_official_game"] = sum(aliases[key] for key in ambiguous)
    mapping = {key: value for key, value in mapping.items() if value not in ambiguous}
    return mapping, dict(reasons)


def prepare(directory: Path, cache: Path, *, progress=False) -> dict:
    info, config = source_manifest(), protocol()
    verify(directory, info=info)
    cache.mkdir(parents=True, exist_ok=True)
    metadata, partitions = [], []
    counts = Counter()
    for file in info["files"]:
        if not file["name"].endswith(".parquet"):
            continue
        path = directory / file["name"]
        counts["raw_rows"] += pq.ParquetFile(path).metadata.num_rows
        frame = pq.read_table(path, columns=COLUMNS, filters=[
            ("book", "in", BOOKS), ("market", "in", ("moneyline", "total runs")),
        ]).to_pandas()
        counts["selected_full_game_traditional_book_ticks"] += len(frame)
        frame["ts"] = pd.to_datetime(frame.ts, utc=True)
        frame["start_time"] = pd.to_datetime(frame.start_time, utc=True)
        metadata.append(frame[["game_id", "home_team", "away_team", "start_time"]].drop_duplicates())
        window = frame.start_time - frame.ts
        frame = frame[(window > pd.Timedelta(seconds=0)) & (window <= pd.Timedelta(
            seconds=config["entry_window_seconds"] + config["freshness_seconds"],
        ))].copy()
        counts["ticks_in_entry_window_and_warmup"] += len(frame)
        out = cache / file["name"]
        frame.to_parquet(out, index=False)
        partitions.append({"name": file["name"], "sha256": hashlib.sha256(out.read_bytes()).hexdigest()})
        if progress:
            print(f"Prepared {file['name']}: {len(frame)} original ticks", flush=True)
    all_metadata = pd.concat(metadata, ignore_index=True).drop_duplicates()
    games, rejected_results = official_games(directory / "mlb-schedule.json", config["settlement_grace_seconds"])
    mapping, rejected_matches = match_events(all_metadata, games)
    output = {
        "schema_version": 1, "source": info, "counts": dict(counts),
        "source_game_ids": all_metadata.game_id.nunique(), "official_score_records": len(games),
        "matched_regular_games": len(set(mapping.values())), "matched_source_ids": len(mapping),
        "result_exclusions": rejected_results, "matching_exclusions": rejected_matches,
        "games": {key: value for key, value in games.items() if key in set(mapping.values())},
        "source_to_official_game": mapping, "cache_partitions": partitions,
        "protocol_sha256": hashlib.sha256((ROOT / "selection-protocol.json").read_bytes()).hexdigest(),
        "preparation_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "limitations": [
            "Observed ticks are provider records, not proof of accepted bets or every bookmaker update.",
            "Only uniquely matched final regular-season games with official scores and timing are eligible.",
            "Equal-time source conflicts are unavailable, rather than resolved by arbitrary row order.",
            "Minute replay frames are derived evaluations; they are not additional original observations.",
            "Quote freshness is bounded by recorded ticks. Quiet prices expire; no unlimited carry or interpolation.",
            "Posted limits are retained for audit. Common-currency accepted limits are unverified; paper caps remain assumptions.",
            "The settlement clock adds official duration, reported delays and a five-minute grading proxy; actual bookmaker grading time is unavailable.",
        ],
    }
    (cache / "preparation.json").write_text(json.dumps(output, indent=2) + "\n")
    return output


def load_preparation(cache: Path) -> dict:
    value = json.loads((cache / "preparation.json").read_text())
    if value["protocol_sha256"] != hashlib.sha256((ROOT / "selection-protocol.json").read_bytes()).hexdigest():
        raise ValueError("Replay cache protocol differs; prepare again")
    if value["preparation_source_sha256"] != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError("Replay cache source differs; prepare again")
    for file in value["cache_partitions"]:
        if hashlib.sha256((cache / file["name"]).read_bytes()).hexdigest() != file["sha256"]:
            raise ValueError("Replay cache hash mismatch")
    return value


def event_packets(ticks: pd.DataFrame, event: str, game: dict, config: dict, diagnostics: Counter):
    """Apply every update through each clock tick before reading a complete live board."""
    ticks = ticks.sort_values("ts", kind="stable")
    duplicates = ticks.duplicated(["ts", "book", "market", "side"], keep=False)
    conflicts = set()
    if duplicates.any():
        keys = ["ts", "book", "market", "side"]
        repeated = ticks[duplicates].copy()
        active = ~(repeated.is_suspended | repeated.is_alt | repeated.is_deleted) & repeated.odds.gt(1.02)
        active &= repeated.max_bet_size.isna() | repeated.max_bet_size.gt(0)
        prices = repeated[active].drop_duplicates(keys + ["line", "odds"]).groupby(keys, dropna=False).size()
        conflicts.update(prices[prices > 1].index)
        statuses = repeated.assign(_active=active).groupby(keys + ["line"], dropna=False)._active.nunique()
        conflicts.update(key[:-1] for key in statuses[statuses > 1].index)
        diagnostics["conflicting_equal_time_keys"] += len(conflicts)
    start = ticks.start_time.min() - timedelta(seconds=config["entry_window_seconds"])
    end = min(ticks.start_time.max(), pd.Timestamp(game["first_pitch"]))
    clock = start.ceil(f"{config['replay_step_seconds']}s")
    records = list(ticks.itertuples(index=False))
    cursor, state = 0, {}
    while clock < end:
        while cursor < len(records) and records[cursor].ts <= clock:
            row = records[cursor]
            cursor += 1
            key = (row.book, row.market, row.side)
            conflict = (row.ts, *key) in conflicts
            if conflict:
                state.pop(key, None)
                continue
            previous = state.get(key)
            same_line = previous is not None and (
                (pd.isna(previous.line) and pd.isna(row.line)) or previous.line == row.line
            )
            unavailable = bool(row.is_deleted or row.is_suspended or row.is_alt)
            if unavailable:
                if same_line:
                    state.pop(key, None)
                diagnostics["unavailable_updates_seen"] += 1
                continue
            if pd.isna(row.odds) or row.odds <= 1.02 or (pd.notna(row.max_bet_size) and row.max_bet_size <= 0):
                state.pop(key, None)
                continue
            state[key] = row
        boards = {}
        for (book, kind, side), row in state.items():
            if clock - row.ts > timedelta(seconds=config["freshness_seconds"]):
                continue
            seconds = (row.start_time - clock).total_seconds()
            if not 0 < seconds <= config["entry_window_seconds"]:
                continue
            if kind == "moneyline" and (side not in ("home", "away") or pd.notna(row.line)):
                continue
            if kind == "total runs" and (side not in ("over", "under") or pd.isna(row.line)
                                         or row.line <= 0 or row.line % 1 != 0.5):
                continue
            line = None if kind == "moneyline" else Decimal(str(row.line))
            boards.setdefault((book, kind, line), {})[side] = row
        complete = {key: rows for key, rows in boards.items() if set(rows) == (
            {"home", "away"} if key[1] == "moneyline" else {"over", "under"}
        )}
        groups = Counter((kind, line) for book, kind, line in complete)
        quotes = []
        for (book, kind, line), rows in complete.items():
            if groups[(kind, line)] < 2:
                continue
            market = MarketKey(event_id=event, market_type="moneyline" if kind == "moneyline" else "total",
                               period="full_game", settlement_rules="assumed_mlb_full_game_including_extra_innings",
                               line=line, outcome_ids=("home", "away") if kind == "moneyline" else ("over", "under"))
            for side, row in rows.items():
                source_price = str(row.odds)
                quotes.append(Quote(market=market, sportsbook_id=book, outcome_id=side,
                                    source_price=source_price, source_format="decimal",
                                    decimal_odds=normalize_price(source_price, "decimal"),
                                    quoted_at=row.ts.to_pydatetime(), observed_at=row.ts.to_pydatetime()))
        diagnostics["grid_ticks_considered"] += 1
        if quotes:
            diagnostics["evaluation_event_frames"] += 1
            diagnostics["evaluation_market_frames"] += len({q.market for q in quotes})
            yield Snapshot(
                schema_version=1, snapshot_id=f"{event}:{clock.isoformat()}", captured_at=clock.to_pydatetime(),
                quotes=tuple(sorted(quotes, key=lambda quote: quote.model_dump_json())), events={event: EventInfo(home_team=game["home"], away_team=game["away"],
                                                             commence_time=pd.Timestamp(game["first_pitch"]).to_pydatetime())},
            )
        clock += timedelta(seconds=config["replay_step_seconds"])


def replay(cache: Path, preparation: dict, *, diagnostics: Counter | None = None):
    config = protocol()
    diagnostics = Counter() if diagnostics is None else diagnostics
    mapping, games = preparation["source_to_official_game"], preparation["games"]
    # Partitions are by game date. Collect one day's packets, then globally merge clocks across games.
    for file in preparation["cache_partitions"]:
        frame = pd.read_parquet(cache / file["name"])
        frame = frame[frame.game_id.isin(mapping)].copy()
        frames = []
        for source_id, ticks in frame.groupby("game_id", sort=True):
            event = mapping[source_id]
            ticks = ticks[ticks.ts < pd.Timestamp(games[event]["first_pitch"])]
            if len(ticks):
                frames.extend(event_packets(ticks, event, games[event], config, diagnostics))
        yield from sorted(frames, key=lambda packet: (packet.captured_at, next(iter(packet.events))))


def settlements(preparation: dict) -> dict[str, Settlement]:
    return {event: Settlement(event_id=event, commence_time=pd.Timestamp(game["first_pitch"]).to_pydatetime(),
                              settled_at=pd.Timestamp(game["settled_at"]).to_pydatetime(),
                              home_score=game["home_score"], away_score=game["away_score"])
            for event, game in preparation["games"].items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "prepare"))
    parser.add_argument("--directory", type=Path, default=ROOT / "raw")
    parser.add_argument("--cache", type=Path, default=ROOT / "cache")
    args = parser.parse_args()
    if args.action == "fetch":
        fetch(args.directory, info=source_manifest())
        print("Verified pinned SmartStake ticks and official MLB results")
    else:
        result = prepare(args.directory, args.cache, progress=True)
        print(json.dumps({key: result[key] for key in (
            "source_game_ids", "official_score_records", "matched_regular_games", "matching_exclusions",
        )}))


if __name__ == "__main__":
    main()
