"""Shared runtime selection for the actual sportsbook feed."""

import os
from pathlib import Path

from app.sources import LiveConfig

DEFAULT_CONFIG = Path(__file__).parent / "config/nba-us.json"


def live_config_path() -> Path:
    return Path(os.environ.get("ARBEDGE_LIVE_CONFIG", str(DEFAULT_CONFIG)))


def source_name() -> str:
    explicit = os.environ.get("ARBEDGE_SOURCE")
    if explicit:
        return explicit
    return "odds-api-" + LiveConfig.model_validate_json(live_config_path().read_text()).sport_key


def source_metadata() -> dict:
    if os.environ.get("ARBEDGE_FEED_MODE") == "recorded":
        return {"mode": "recorded", "label": "Recorded snapshots", "configured": True}
    config = LiveConfig.model_validate_json(live_config_path().read_text())
    configured = bool(os.environ.get("ODDS_API_KEY", "").strip())
    return {
        "mode": "live", "label": f"The Odds API · {config.sport_key.replace('_', ' ')}",
        "configured": configured,
        "setup_message": None if configured else "Add ODDS_API_KEY to .env and restart the API and worker to receive sportsbook odds.",
        "configured_books": [
            {"id": key, "name": rule.display_name or key} for key, rule in config.books.items()
        ],
    }
