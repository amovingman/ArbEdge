"""Fetch and audit a pinned, free, noncommercial historical odds archive."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

ROOT = Path("data/historical/oddsgap")
BOOKS = frozenset({
    "ballybet", "betmgm", "betonlineag", "betparx", "betrivers", "bovada",
    "draftkings", "espnbet", "fanatics", "fanduel", "hardrockbet", "lowvig",
    "mybookieag", "pinnacle", "williamhill_us",
})
SPORTS = frozenset({
    "americanfootball_ncaaf", "americanfootball_nfl", "basketball_nba", "basketball_wnba",
    "basketball_ncaab", "baseball_mlb", "icehockey_nhl", "soccer_usa_mls", "soccer_epl",
    "soccer_italy_serie_a", "soccer_spain_la_liga", "soccer_france_ligue_one",
    "soccer_uefa_champs_league", "soccer_germany_bundesliga",
})
FRAME = ["snapshot_ts", "game_id", "market", "line"]
BOARD = FRAME + ["book"]


def manifest() -> dict:
    return json.loads((ROOT / "manifest.json").read_text())


def verify(directory: Path, *, info: dict | None = None) -> dict:
    info = manifest() if info is None else info
    for file in info["files"]:
        path = directory / file["name"]
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != file["sha256"]:
            raise ValueError(f"Missing or mismatched historical file: {file['name']}")
    return info


def fetch(directory: Path, *, info: dict | None = None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    info = manifest() if info is None else info
    for file in info["files"]:
        target = directory / file["name"]
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest() != file["sha256"]:
                raise ValueError(f"Existing historical file has the wrong hash: {target.name}")
            continue
        temporary = target.with_suffix(target.suffix + ".part")
        try:
            with urlopen(file["url"], timeout=30) as response, temporary.open("wb") as output:
                remaining = file["bytes"]
                while chunk := response.read(min(1024 * 1024, remaining + 1)):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError("Historical download exceeded its pinned size")
                    output.write(chunk)
            if remaining or hashlib.sha256(temporary.read_bytes()).hexdigest() != file["sha256"]:
                raise ValueError("Historical download differs from its pinned manifest")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    verify(directory, info=info)


def prepare_prices(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """No filling or interpolation: one complete observed book board per original tick."""
    data = raw.copy()
    for column in ("snapshot_ts", "commence_time"):
        data[column] = pd.to_datetime(data[column], utc=True, errors="coerce", format="ISO8601")
    valid = (
        data.book.isin(BOOKS) & data.sport.isin(SPORTS)
        & data.snapshot_ts.notna() & data.commence_time.notna()
        & (data.snapshot_ts < data.commence_time)
        & data.american_odds.notna() & (data.american_odds.abs() >= 100)
        & (data.american_odds.mod(1) == 0)
        & (data.market.eq("ml") & data.line.isna()
           | data.market.eq("total") & data.line.gt(0) & data.line.mod(1).eq(0.5))
    )
    data = data.loc[valid].copy()
    if data.duplicated(BOARD + ["side"]).any():
        raise ValueError("Duplicate historical quote identity/time")
    soccer = data.sport.str.startswith("soccer_")
    data["_expected"] = 3
    data.loc[soccer & data.market.eq("ml"), "_expected"] = 7
    data.loc[data.market.eq("total"), "_expected"] = 24
    data["_side"] = data.side.map({"home": 1, "away": 2, "draw": 4, "over": 8, "under": 16}).fillna(0).astype(int)
    data["_board"] = data.groupby(BOARD, dropna=False, sort=False).ngroup()
    boards = data.groupby("_board").agg(mask=("_side", "sum"), expected=("_expected", "first"), n=("side", "size"))
    complete = boards[(boards["mask"] == boards.expected) & (boards.n == boards.expected.map({3: 2, 7: 3, 24: 2}))].index
    data = data[data._board.isin(complete)].copy()
    # An event-market tick must contain at least two complete traditional-book boards.
    frame_books = data.groupby(FRAME, dropna=False).book.transform("nunique")
    data = data[frame_books >= 2].drop(columns=["_expected", "_side", "_board"])
    consistency = data.groupby("game_id")[["home", "away", "sport"]].nunique()
    inconsistent = consistency.index[(consistency > 1).any(axis=1)]
    # Do not retrospectively decide which version of an ambiguous event was correct.
    data = data[~data.game_id.isin(inconsistent)]
    changing_starts = data.groupby("game_id").commence_time.nunique()
    return data.sort_values(FRAME + ["book", "side"], na_position="first"), {
        "raw_quote_rows": len(raw), "rows_after_basic_filters": int(valid.sum()),
        "accepted_quote_rows": len(data), "excluded_quote_rows": len(raw) - len(data),
        "ambiguous_event_ids": sorted(map(str, inconsistent)),
        "events_with_schedule_revisions": int((changing_starts > 1).sum()),
    }


def read_prices(directory: Path) -> tuple[pd.DataFrame, dict]:
    verify(directory)
    raw = pd.concat([pd.read_parquet(directory / name) for name in (
        "game_lines-part-0.parquet", "game_lines-part-1.parquet",
    )], ignore_index=True)
    return prepare_prices(raw)


def read_results(directory: Path) -> dict:
    """Only scores/identity enter settlement; closing prices/features never enter selection."""
    frame = pd.read_parquet(directory / "team_results.parquet")
    results = {}
    for game, rows in frame.groupby("game_id", sort=True):
        if len(rows) != 2 or set(rows.venue) != {"home", "away"}:
            continue
        home = rows[rows.venue.eq("home")].iloc[0]
        away = rows[rows.venue.eq("away")].iloc[0]
        if (
            pd.isna(home.team_score) or pd.isna(away.team_score)
            or home.team != away.opponent or away.team != home.opponent
            or home.team_score != away.opp_score or away.team_score != home.opp_score
            or min(home.team_score, away.team_score) < 0
            or int(home.team_score) != home.team_score or int(away.team_score) != away.team_score
            or pd.Timestamp(home.commence_time) != pd.Timestamp(away.commence_time)
        ):
            continue
        results[game] = {
            "home": home.team, "away": away.team,
            "home_score": int(home.team_score), "away_score": int(away.team_score),
            "commence_time": pd.Timestamp(home.commence_time).isoformat(),
        }
    return results


def audit(directory: Path) -> dict:
    prices, selection = read_prices(directory)
    results = read_results(directory)
    frames = prices.groupby(FRAME, dropna=False)
    scored = prices[prices.game_id.isin(results)]
    matching = scored.apply(lambda row: (
        row.home == results[row.game_id]["home"] and row.away == results[row.game_id]["away"]
        and row.snapshot_ts < pd.Timestamp(results[row.game_id]["commence_time"])
    ), axis=1)
    scored = scored.loc[matching]
    return {
        "schema_version": 1, "provenance": manifest(), "selection": selection,
        "books": sorted(prices.book.unique()), "events": prices.game_id.nunique(),
        "scan_timestamps": prices.snapshot_ts.nunique(),
        "cross_book_market_snapshots": len(frames),
        "complete_bookmaker_board_snapshots": len(prices.groupby(BOARD, dropna=False)),
        "market_snapshot_counts": {key: len(group.groupby(FRAME, dropna=False)) for key, group in prices.groupby("market")},
        "first_observation": prices.snapshot_ts.min().isoformat(),
        "last_observation": prices.snapshot_ts.max().isoformat(),
        "score_records": len(results), "score_matched_events": scored.game_id.nunique(),
        "score_matched_cross_book_snapshots": len(scored.groupby(FRAME, dropna=False)),
        "meets_50000_cross_book_snapshots": len(frames) >= 50000,
        "definitions": {
            "cross_book_market_snapshot": "Unique original (UTC capture time, event, market, line) with complete outcomes at >=2 traditional sportsbooks; no resampling.",
            "bookmaker_board_snapshot": "Unique original (UTC capture time, event, market, line, book) with every required outcome.",
            "scan_timestamp": "Unique source capture time, not multiplied by books, markets or outcomes.",
        },
        "limitations": [
            "Publisher-described captured prices, not independently authenticated sportsbook execution records.",
            "CC BY-NC 4.0: noncommercial research with attribution; raw downloads are excluded from Git and Docker.",
            "Capture time is availability; independent bookmaker update time, accepted limits and actual fills are absent.",
            "Scheduled starts can change between observations. Preserve each observed schedule; score matching uses stable event/team identity and excludes captures after the result file's start.",
            "Moneylines plus half-point totals only; exchanges, prediction markets, quarter/integer totals and spreads excluded.",
            "Full-game including overtime for non-soccer, regulation for soccer, assumed compatible across selected books; cancellations/void rules not verified.",
            "Result coverage is smaller than odds coverage; score-missing/identity-mismatched observations cannot establish settled paper ROI.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "audit"))
    parser.add_argument("--directory", type=Path, default=ROOT / "raw")
    parser.add_argument("--output", type=Path, default=Path("artifacts/milestone-7/data-audit.json"))
    args = parser.parse_args()
    if args.action == "fetch":
        fetch(args.directory)
        print("Verified the pinned noncommercial research archive")
        return
    result = audit(args.directory)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in (
        "cross_book_market_snapshots", "complete_bookmaker_board_snapshots", "scan_timestamps",
        "score_matched_cross_book_snapshots", "meets_50000_cross_book_snapshots",
    )}))


if __name__ == "__main__":
    main()
