"""Combine birds and forecast weather: one row per radar per night.

Usage (from the NightFlight folder, after data_cleaning.py and download_weather_data.py):
    uv run ml/build_training_table.py

Reads  data/processed/nights.csv and data/raw/forecast/<model>/
Writes data/processed/training_table.csv

Rule for every column except "birds": we must already know it when we predict,
on the morning two days before the night.
"""

import numpy as np
import pandas as pd

from data_cleaning import OUTPUT_FILE as NIGHTS_FILE
from data_cleaning import RADARS
from download_weather_data import FORECAST_DIR

WEATHER_MODEL = "jma_gsm"
TABLE_FILE = NIGHTS_FILE.with_name("training_table.csv")

SPRING = [2, 3, 4, 5]
AUTUMN = [8, 9, 10, 11]
HEADING = {"spring": 45, "autumn": 225}  # degrees: birds fly north-east, then south-west

# where the birds take off: one place close by, one further away
SOURCES = {
    "spring": {"near": "north_france", "far": "west_france"},
    "autumn": {"near": "denmark", "far": "norway"},
}

NIGHT_START, NIGHT_END = 18, 5  # UTC, both hours included
BIRD_DELAY = 5                  # radar data can be 2 days late, so this is the last night we surely have


def saved_forecast(place):
    """The hourly forecasts we downloaded for training."""
    files = sorted((FORECAST_DIR / WEATHER_MODEL / place).glob("*.csv"))
    if not files:
        raise SystemExit(f"No forecasts for {place}, run download_weather_data.py first")
    return pd.concat([pd.read_csv(f, parse_dates=["time"]) for f in files])


def nightly_weather(hours):
    """Turn hourly forecasts for one place into one row per night."""
    hours = hours.set_index("time")
    hours = hours[(hours.index.hour >= NIGHT_START) | (hours.index.hour <= NIGHT_END)].copy()

    # 350 and 10 degrees are both north, but their average is 180 (south). So average the
    # wind as two arrows: how hard it pushes to the east, and how hard to the north.
    angle = np.radians(hours["wind_direction"])
    hours["push_east"] = -hours["wind_speed"] * np.sin(angle)
    hours["push_north"] = -hours["wind_speed"] * np.cos(angle)

    # 02:00 on 18 October belongs to the night of 17 October
    night = (hours.index - pd.Timedelta(hours=12)).strftime("%Y-%m-%d")
    columns = ["push_east", "push_north", "wind_speed", "rain", "temperature", "pressure", "clouds"]
    return hours.groupby(night)[columns].mean()


def add_tailwind(weather, heading):
    """Tailwind: wind in the back is positive, wind in the face is negative (m/s)."""
    angle = np.radians(heading)
    weather = weather.copy()
    weather["tailwind"] = weather["push_east"] * np.sin(angle) + weather["push_north"] * np.cos(angle)
    weather["sidewind"] = (
        weather["push_east"] * np.cos(angle) - weather["push_north"] * np.sin(angle)
    ).abs()
    return weather.drop(columns=["push_east", "push_north"])


def weather_columns(radar, season, get_forecast):
    """All weather columns for one radar in one season."""
    here = add_tailwind(nightly_weather(get_forecast(radar)), HEADING[season])
    table = here.copy()
    # birds wait for bad weather to pass, then leave together
    before = here.shift(1)
    for name in ["tailwind", "rain", "temperature", "pressure"]:
        table[f"{name}_change"] = here[name] - before[name]
    for distance, place in SOURCES[season].items():
        there = add_tailwind(nightly_weather(get_forecast(place)), HEADING[season])
        for name in ["tailwind", "rain", "temperature", "clouds"]:
            table[f"{distance}_{name}"] = there[name]
    return table


def bird_history(nights, until=None):
    """What we already know about birds at this radar, at least BIRD_DELAY nights old."""
    birds = nights.set_index("night")["birds"]
    every_night = pd.date_range(birds.index.min(), until or birds.index.max()).strftime("%Y-%m-%d")
    known = birds.reindex(every_night).shift(BIRD_DELAY)
    return pd.DataFrame({
        "last_birds": known,
        "last_week_birds": known.rolling(7, min_periods=2).mean(),
    })


def add_inputs(rows, radar, season, history, get_forecast=saved_forecast):
    """Add everything the model may see. Training and the live site both use this function,
    so the live inputs can never be calculated differently from the training inputs.
    """
    rows = rows.copy()
    rows.insert(2, "season", season)
    rows["day_of_year"] = pd.to_datetime(rows["night"]).dt.day_of_year
    return (
        rows.join(history, on="night")
        .join(weather_columns(radar, season, get_forecast), on="night")
        .round(2)
    )


def build(nights):
    parts = []
    for radar in RADARS:
        table = nights[nights["radar"] == radar]
        if table.empty:
            continue
        history = bird_history(table)
        month = pd.to_datetime(table["night"]).dt.month
        for season, months in {"spring": SPRING, "autumn": AUTUMN}.items():
            rows = table[month.isin(months) & table["reliable"]][["radar", "night", "birds"]]
            parts.append(add_inputs(rows, radar, season, history))
    table = pd.concat(parts)
    # without any forecast there is nothing to learn from
    return table.dropna(subset=["tailwind"]).sort_values(["night", "radar"])


def main():
    table = build(pd.read_csv(NIGHTS_FILE))
    table.to_csv(TABLE_FILE, index=False)
    print(f"saved {TABLE_FILE}")
    print(f"{len(table)} rows, {len(table.columns)} columns, {table['night'].nunique()} different nights")

    print("\nrows per year:")
    year = table["night"].str[:4].rename("year")
    print(pd.crosstab(table["radar"], year).to_string())

    empty = table.isna().mean().mul(100).round(1)
    print("\nempty values (%):")
    print(empty[empty > 0].to_string() if empty.any() else "none")

    # a first look, only at the training years so the test years stay a surprise
    train = table[year <= "2024"]
    if len(train):
        busy = train.groupby(["radar", "season"])["birds"].rank(pct=True) >= 0.9
        look = ["birds", "tailwind", "sidewind", "rain", "clouds", "near_tailwind", "near_rain"]
        summary = train.groupby([train["season"], np.where(busy, "busiest 10%", "other nights")])[look]
        print("\nforecast on busy nights and other nights, up to 2024 (average):")
        print(summary.mean().round(2).to_string())


if __name__ == "__main__":
    main()
