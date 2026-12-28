"""Where the API gets its data: the JSON files written by the scripts in ml/."""

import json
import os
from functools import lru_cache
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
LIVE_DIR = Path(os.getenv("LIVE_DIR", PROJECT_DIR / "data" / "live"))
STOPS_FILE = Path(__file__).with_name("official_stops.json")


class DataMissing(Exception):
    """A file the API needs is not there (yet)."""


@lru_cache(maxsize=16)
def _read(path, changed_at):
    # changed_at is part of the cache key: a new version of the file is read again,
    # an unchanged file is read only once
    return json.loads(path.read_text())


def read_json(path, default=None):
    try:
        return _read(path, path.stat().st_mtime_ns)
    except FileNotFoundError:
        if default is not None:
            return default
        raise DataMissing(path.name) from None


def forecast():
    return read_json(LIVE_DIR / "forecast.json")


def replay():
    return read_json(LIVE_DIR / "replay.json")


def predictions():
    return read_json(LIVE_DIR / "predictions.json", default=[])


def status():
    """What check_forecasts.py found: how good the last forecasts were, and any warnings."""
    return read_json(LIVE_DIR / "status.json", default={"warnings": []})


def official_stops():
    return set(read_json(STOPS_FILE)["nights"])
