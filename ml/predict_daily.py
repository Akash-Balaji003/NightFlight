"""Predict the night two days from now with the champion model. Meant to run every morning.

Usage (from the NightFlight folder):
    uv run ml/predict_daily.py
    uv run ml/predict_daily.py 2026-10-17     a night in the past, to try it out

Needs data/live/champion.joblib, made by export_champion.py. MLflow is not needed here, so this
also runs in a small container online.

Writes data/live/forecast.json      what the site shows now
       data/live/predictions.json   every live prediction we ever made, never changed afterwards
       data/live/live_rows.csv      what the models saw and predicted, one row per radar per night

If there is a challenger, it predicts every night too. Nobody sees that on the site, it is only
saved, so retrain.py can compare the two models later ("shadow mode").
"""

import json
import sys

import joblib
import pandas as pd
import requests

from build_training_table import (
    AUTUMN, BIRD_DELAY, SOURCES, SPRING, WEATHER_MODEL, add_inputs, bird_history,
)
from data_cleaning import DATA_DIR, RADARS, clean_radar
from download_radar import BUCKET_URL
from download_weather_data import AREAS, COLUMNS, get_forecast
from region import busier_than, region_level
from train import make_inputs

LIVE_DIR = DATA_DIR / "live"
CHAMPION_FILE = LIVE_DIR / "champion.joblib"
CHALLENGER_FILE = LIVE_DIR / "challenger.joblib"
ROWS_FILE = LIVE_DIR / "live_rows.csv"
DAILY_DIR = DATA_DIR / "raw" / "radar_daily"
NEWEST_URL = "https://api.open-meteo.com/v1/forecast"
DAYS_AHEAD = 2
STOP_SHARE = "0.10"  # the advice on the site: stop on about 10% of the nights


def get_season(night):
    month = pd.Timestamp(night).month
    return "spring" if month in SPRING else "autumn" if month in AUTUMN else None


def next_season_start(night):
    day = pd.Timestamp(night)
    while get_season(day) is None:
        day += pd.Timedelta(days=1)
    return day.strftime("%Y-%m-%d")


def newest_forecast(name, night, today):
    """Hourly forecast around one night, with the same columns as the training data."""
    place = {**RADARS, **AREAS}[name]
    start = (pd.Timestamp(night) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    end = (pd.Timestamp(night) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    if night < today:  # a night in the past: the forecast as it was 3 days before
        return get_forecast(WEATHER_MODEL, place, start, end)

    response = requests.get(
        NEWEST_URL,
        params={
            "latitude": place["lat"], "longitude": place["lon"],
            "start_date": start, "end_date": end, "hourly": ",".join(COLUMNS),
            "models": WEATHER_MODEL, "wind_speed_unit": "ms", "timezone": "UTC",
        },
        timeout=60,
    )
    response.raise_for_status()
    hours = pd.DataFrame(response.json()["hourly"])[["time", *COLUMNS]]
    hours.columns = ["time", *COLUMNS.values()]
    hours["time"] = pd.to_datetime(hours["time"], utc=True)
    return hours


def daily_files(radar, days):
    """Download the radar files of these days. A day that is not online yet is skipped."""
    paths = []
    for day in days:
        name = f"{radar}_vpts_{day:%Y%m%d}.csv"
        path = DAILY_DIR / radar / name
        if not path.exists():
            response = requests.get(f"{BUCKET_URL}/baltrad/daily/{radar}/{day:%Y}/{name}", timeout=60)
            if response.status_code == 404:
                print(f"  {name} is not there yet")
                continue
            response.raise_for_status()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)
        paths.append(path)
    return paths


def recent_birds(radar, night):
    """Download and clean the last bird counts we could have when predicting this night."""
    empty = pd.DataFrame({"last_birds": [None], "last_week_birds": [None]}, index=[night], dtype=float)
    if night >= RADARS[radar].get("faulty_from", "9999"):
        return empty

    last_day = pd.Timestamp(night) - pd.Timedelta(days=BIRD_DELAY - 1)
    paths = daily_files(radar, pd.date_range(end=last_day, periods=9))
    if not paths:
        return empty
    history = bird_history(clean_radar(radar, paths), until=night)
    return history if night in history.index else empty


def live_table(night, today):
    """The same table as in training, but for one night and without the answer."""
    season = get_season(night)
    forecasts = {
        name: newest_forecast(name, night, today) for name in [*RADARS, *SOURCES[season].values()]
    }
    parts = []
    for radar in RADARS:
        rows = pd.DataFrame({"radar": [radar], "night": [night], "birds": [float("nan")]})
        parts.append(add_inputs(rows, radar, season, recent_birds(radar, night), forecasts.get))
    return pd.concat(parts, ignore_index=True)


def predict_night(night, today):
    """Returns the forecast for the site, and the rows with what the models saw and predicted."""
    champion = joblib.load(CHAMPION_FILE)
    rules = champion["rules"]
    table = live_table(night, today)
    inputs = make_inputs(table)
    birds = pd.Series(champion["model"].predict(inputs), index=table.index)
    level = float(region_level(table, birds, rules["scale"]).iloc[0])

    rows = table.assign(champion=birds.round(2), champion_version=champion["version"])
    if CHALLENGER_FILE.exists():
        challenger = joblib.load(CHALLENGER_FILE)
        rows["challenger"] = challenger["model"].predict(inputs).round(2)
        rows["challenger_version"] = challenger["version"]

    return {
        "night": night,
        "made_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%MZ"),
        "model_version": champion["version"],
        "stop": level > rules["limits"][STOP_SHARE],
        "busier_than": busier_than(level, rules),
        "level": round(level, 3),
        "limits": {share: round(limit, 3) for share, limit in rules["limits"].items()},
        "radars": {r: round(float(b), 1) for r, b in zip(table["radar"], birds)},
        "weather": {
            "tailwind": round(float(table["tailwind"].mean()), 1),
            "rain": round(float(table["rain"].mean()), 2),
            "temperature": round(float(table["temperature"].mean()), 1),
        },
    }, rows


def replace_file(path, write):
    """Write a new file first and then swap, so nobody can ever read half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    write(new)
    new.replace(path)


def save_json(path, content):
    replace_file(path, lambda new: new.write_text(json.dumps(content, indent=2)))


def save_table(path, table):
    replace_file(path, lambda new: table.to_csv(new, index=False))


def main(today=None):
    today = today or pd.Timestamp.now("UTC").strftime("%Y-%m-%d")
    night = (pd.Timestamp(today) + pd.Timedelta(days=DAYS_AHEAD)).strftime("%Y-%m-%d")
    if get_season(night) is None:
        start = next_season_start(night)
        save_json(LIVE_DIR / "forecast.json", {"in_season": False, "season_starts": start})
        print(f"{night} is outside the migration season, the next season starts on {start}")
        return

    prediction, rows = predict_night(night, today)
    path = LIVE_DIR / "predictions.json"
    predictions = json.loads(path.read_text()) if path.exists() else []
    if night not in [p["night"] for p in predictions]:  # the first prediction counts
        old = [pd.read_csv(ROWS_FILE)] if ROWS_FILE.exists() else []
        if not old or night not in set(old[0]["night"]):
            save_table(ROWS_FILE, pd.concat([*old, rows], ignore_index=True))
        save_json(path, [*predictions, prediction])
    save_json(LIVE_DIR / "forecast.json", {"in_season": True, **prediction})
    print(f"{night}: busier than {prediction['busier_than']}% of nights, "
          f"advice: {'STOP' if prediction['stop'] else 'keep turning'}")


def try_past_night(night):
    """Show the prediction for a night in the past, nothing is saved."""
    if get_season(night) is None:
        raise SystemExit(f"{night} is outside the migration season")
    prediction, _ = predict_night(night, pd.Timestamp.now("UTC").strftime("%Y-%m-%d"))
    print(json.dumps(prediction, indent=2))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        try_past_night(sys.argv[1])
    else:
        main()
