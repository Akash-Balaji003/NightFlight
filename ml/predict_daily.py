"""Predict the night two days from now with the champion model. Meant to run every morning.

Usage (from the NightFlight folder):
    uv run ml/predict_daily.py
    uv run ml/predict_daily.py 2026-10-17     a night in the past, to try it out

Writes data/live/forecast.json      what the site shows now
       data/live/predictions.json   every live prediction we ever made, never changed afterwards
"""

import json
import logging
import sys

import mlflow
import pandas as pd
import requests

from build_training_table import (
    AUTUMN, BIRD_DELAY, SOURCES, SPRING, WEATHER_MODEL, add_inputs, bird_history,
)
from data_cleaning import DATA_DIR, RADARS, clean_radar
from download_radar import BUCKET_URL
from download_weather_data import AREAS, COLUMNS, get_forecast
from region import busier_than, region_level
from train import PROJECT_DIR, make_inputs
from train_live import REGISTERED_NAME

LIVE_DIR = DATA_DIR / "live"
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


def recent_birds(radar, night):
    """Download and clean the last bird counts we could have when predicting this night."""
    empty = pd.DataFrame({"last_birds": [None], "last_week_birds": [None]}, index=[night], dtype=float)
    if night >= RADARS[radar].get("faulty_from", "9999"):
        return empty

    paths = []
    last_day = pd.Timestamp(night) - pd.Timedelta(days=BIRD_DELAY - 1)
    for day in pd.date_range(end=last_day, periods=9):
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


def load_champion():
    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    version = mlflow.MlflowClient().get_model_version_by_alias(REGISTERED_NAME, "champion")
    model = mlflow.sklearn.load_model(f"models:/{REGISTERED_NAME}@champion")
    rules = mlflow.artifacts.load_dict(f"runs:/{version.run_id}/rules.json")
    return model, rules, int(version.version)


def predict_night(night, today):
    model, rules, version = load_champion()
    table = live_table(night, today)
    birds = pd.Series(model.predict(make_inputs(table)), index=table.index)
    level = float(region_level(table, birds, rules["scale"]).iloc[0])
    return {
        "night": night,
        "made_at": pd.Timestamp.now("UTC").strftime("%Y-%m-%dT%H:%MZ"),
        "model_version": version,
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
    }


def save(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2))


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    today = pd.Timestamp.now("UTC").strftime("%Y-%m-%d")

    if len(sys.argv) > 1:  # trying out a night in the past, nothing is saved
        night = sys.argv[1]
        if get_season(night) is None:
            raise SystemExit(f"{night} is outside the migration season")
        print(json.dumps(predict_night(night, today), indent=2))
        return

    night = (pd.Timestamp(today) + pd.Timedelta(days=DAYS_AHEAD)).strftime("%Y-%m-%d")
    if get_season(night) is None:
        start = next_season_start(night)
        save(LIVE_DIR / "forecast.json", {"in_season": False, "season_starts": start})
        print(f"{night} is outside the migration season, the next season starts on {start}")
        return

    prediction = predict_night(night, today)
    save(LIVE_DIR / "forecast.json", {"in_season": True, **prediction})
    path = LIVE_DIR / "predictions.json"
    predictions = json.loads(path.read_text()) if path.exists() else []
    if night not in [p["night"] for p in predictions]:  # the first prediction counts
        save(path, [*predictions, prediction])
    print(f"{night}: busier than {prediction['busier_than']}% of nights, "
          f"advice: {'STOP' if prediction['stop'] else 'keep turning'}")


if __name__ == "__main__":
    main()
