"""Download weather forecasts as they were made 3 days before each night.

Usage (from the NightFlight folder):
    uv run ml/download_weather_data.py

Writes data/raw/forecast/<model>/<place>/<year>.csv
Safe to stop and start again: finished years are skipped.

This is the weather the prediction model learns from. The weather that really
happened (data/raw/weather) is only for cleaning the radar data. Never mix them up.
"""

import time

import pandas as pd
import requests

from data_cleaning import DATA_DIR, RADARS

FORECAST_DIR = DATA_DIR / "raw" / "forecast"
FORECAST_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"

# "2 days before" would be made in the evening, after our morning prediction. 3 is safe.
DAYS_BEFORE = 3

# weather model -> first year with old forecasts
MODELS = {
    "jma_gsm": 2021,       # Japan's global model, has every year we need
    "ecmwf_ifs025": 2024,  # Europe's model, only from early 2024
}

# where the birds come from: the north in autumn, the south in spring
AREAS = {
    "norway": {"lat": 58.5, "lon": 8.0},
    "denmark": {"lat": 56.0, "lon": 9.5},
    "north_france": {"lat": 49.5, "lon": 1.5},
    "west_france": {"lat": 46.5, "lon": 0.0},
}

# name at Open-Meteo -> name in our files
COLUMNS = {
    "wind_speed_10m": "wind_speed",          # m/s
    "wind_direction_10m": "wind_direction",  # degrees, where the wind comes FROM
    "precipitation": "rain",                 # mm per hour
    "temperature_2m": "temperature",         # degrees Celsius
    "pressure_msl": "pressure",              # hPa
    "cloud_cover": "clouds",                 # percent
}


def get_forecast(model, place, start, end):
    """Hourly forecasts for one place, made DAYS_BEFORE days earlier."""
    names = [f"{name}_previous_day{DAYS_BEFORE}" for name in COLUMNS]
    params = {
        "latitude": place["lat"],
        "longitude": place["lon"],
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(names),
        "models": model,
        "wind_speed_unit": "ms",
        "timezone": "UTC",
    }
    for attempt in range(1, 6):
        try:
            response = requests.get(FORECAST_URL, params=params, timeout=180)
            response.raise_for_status()
            break
        except requests.RequestException as error:
            if attempt == 5:
                raise
            print(f"  problem ({error}), waiting a minute")
            time.sleep(60)  # the free service has a limit per minute

    table = pd.DataFrame(response.json()["hourly"])[["time"] + names]
    table.columns = ["time"] + list(COLUMNS.values())
    table["time"] = pd.to_datetime(table["time"], utc=True)
    # keep hours with a few gaps, only drop hours without any forecast
    return table.dropna(subset=list(COLUMNS.values()), how="all")


def main():
    today = pd.Timestamp.now("UTC").strftime("%Y-%m-%d")
    places = {**RADARS, **AREAS}
    for model, first_year in MODELS.items():
        for name, place in places.items():
            for year in range(first_year, int(today[:4]) + 1):
                path = FORECAST_DIR / model / name / f"{year}.csv"
                end = min(f"{year}-12-31", today)
                if path.exists() and end != today:
                    continue
                table = get_forecast(model, place, f"{year}-01-01", end)
                path.parent.mkdir(parents=True, exist_ok=True)
                table.to_csv(path, index=False)
                print(f"{model} {name} {year}: {len(table)} hours", flush=True)
    print("done")


if __name__ == "__main__":
    main()