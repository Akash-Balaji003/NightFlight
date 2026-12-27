"""Clean the radar files: one trustworthy number of birds per radar per night.

Usage (from the NightFlight folder):
    uv add pandas requests
    uv run ml/data_cleaning.py

Reads  data/raw/radar/<radar>/*.csv.gz
Writes data/processed/nights.csv
"""

from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RADAR_DIR = DATA_DIR / "raw" / "radar"
WEATHER_DIR = DATA_DIR / "raw" / "weather"
OUTPUT_FILE = DATA_DIR / "processed" / "nights.csv"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"

# skip_lowest: leave out the 0-200 m layer. Decided per radar by comparing with
# data that researchers cleaned by hand (2016 and 2018).
# faulty_from: Aloft's counts for the Dutch radars are far too low from this night on.
# See https://github.com/aloftdata/data-repository/issues/115
RADARS = {
    "bejab": {"lat": 51.1917, "lon": 3.0642, "skip_lowest": False},
    "bewid": {"lat": 49.9136, "lon": 5.5044, "skip_lowest": False},
    "nldhl": {"lat": 52.9528, "lon": 4.7906, "skip_lowest": True, "faulty_from": "2026-06-29"},
    "nlhrw": {"lat": 51.8369, "lon": 5.1381, "skip_lowest": True, "faulty_from": "2026-06-29"},
}

LAYER_KM = 0.2         # every height layer is 200 m thick
MAX_RAIN = 0.1         # mm per hour, more than this and the hour is not trusted
MAX_GUST = 20.0        # m/s, same idea for storms
MIN_GOOD_SHARE = 0.6   # a night needs at least 60% good hours


def load_radar(path):
    """Read one monthly file and average scans saved under the same time."""
    df = pd.read_csv(path, usecols=["datetime", "height", "dens"])
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    return df.groupby(["datetime", "height"], as_index=False)["dens"].mean()


def birds_per_km2(df, skip_lowest):
    """Add up the height layers: birds above one square kilometre at each moment."""
    if skip_lowest:
        df = df[df["height"] >= 200]
    return df.groupby("datetime")["dens"].sum(min_count=1).dropna() * LAYER_KM


def get_weather(radar, month):
    """Hourly weather that really happened, for one month (like "202510").

    Only for cleaning old data. The model must never see this, it only gets forecasts.
    """
    cache = WEATHER_DIR / radar / f"{month}.csv"
    if cache.exists():
        return pd.read_csv(cache, index_col="time", parse_dates=["time"])

    # one extra day on both sides, because a night continues after midnight
    start = pd.Timestamp(f"{month[:4]}-{month[4:]}-01")
    end = start + pd.offsets.MonthEnd(1) + pd.Timedelta(days=1)
    today = pd.Timestamp.now("UTC").tz_localize(None).normalize()
    response = requests.get(
        WEATHER_URL,
        params={
            "latitude": RADARS[radar]["lat"],
            "longitude": RADARS[radar]["lon"],
            "start_date": (start - pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
            "end_date": min(end, today).strftime("%Y-%m-%d"),
            "hourly": "precipitation,wind_gusts_10m,is_day",
            "wind_speed_unit": "ms",
            "timezone": "UTC",
        },
        timeout=60,
    )
    response.raise_for_status()

    weather = pd.DataFrame(response.json()["hourly"])
    weather.columns = ["time", "rain", "gust", "is_day"]
    weather["time"] = pd.to_datetime(weather["time"], utc=True)
    weather = weather.set_index("time")
    # the 18:00 value covers 17:00-18:00, so move it to the hour it describes
    weather[["rain", "gust"]] = weather[["rain", "gust"]].shift(-1)

    if end < today - pd.Timedelta(days=7):  # recent weather is still being filled in
        cache.parent.mkdir(parents=True, exist_ok=True)
        weather.to_csv(cache)
    return weather


def night_of(times):
    """02:00 on 18 October belongs to the night of 17 October."""
    return (times - pd.Timedelta(hours=12)).strftime("%Y-%m-%d")


def is_dark(weather):
    """True for hours that are dark from start to end, so the sunrise hour is left out."""
    return (weather["is_day"] == 0) & (weather["is_day"].shift(-1) == 0)


def clean_radar(radar, paths, skip_lowest=None):
    """All steps for one radar. Returns one row per night."""
    if skip_lowest is None:
        skip_lowest = RADARS[radar]["skip_lowest"]
    paths = sorted(paths)
    birds = pd.concat([birds_per_km2(load_radar(p), skip_lowest) for p in paths]).sort_index()

    months = sorted({p.name.split("_")[2][:6] for p in paths})
    hours = pd.concat([get_weather(radar, m) for m in months])
    hours = hours[~hours.index.duplicated()].sort_index()
    hours["birds"] = birds.resample("h").mean()

    hours = hours[is_dark(hours)].copy()
    hours["night"] = night_of(hours.index)
    # missing rain, wind or radar data counts as not good
    hours["good"] = (
        (hours["rain"] <= MAX_RAIN) & (hours["gust"] <= MAX_GUST) & hours["birds"].notna()
    )

    nights = hours.groupby("night").agg(good_share=("good", "mean"))
    nights["birds"] = hours[hours["good"]].groupby("night")["birds"].mean()
    # before removing anything, only used by check_nights.py to find mistakes in our rules
    nights["birds_unfiltered"] = hours.groupby("night")["birds"].mean()
    if "faulty_from" in RADARS[radar]:
        nights.loc[nights.index >= RADARS[radar]["faulty_from"], "good_share"] = 0.0
    nights["reliable"] = nights["good_share"] >= MIN_GOOD_SHARE
    nights.loc[~nights["reliable"], "birds"] = None  # "couldn't measure" is not zero birds

    first, last = night_of(birds.index[[0, -1]])
    nights = nights.loc[first:last].round({"birds": 1, "birds_unfiltered": 1, "good_share": 2}).reset_index()
    nights.insert(0, "radar", radar)
    return nights[["radar", "night", "birds", "good_share", "reliable", "birds_unfiltered"]]


def main():
    tables = []
    for radar in RADARS:
        paths = list((RADAR_DIR / radar).glob("*.csv.gz"))
        if not paths:
            print(f"{radar}: no files, skipped")
            continue
        nights = clean_radar(radar, paths)
        print(f"{radar}: {len(paths)} files, {len(nights)} nights, {nights['reliable'].sum()} reliable")
        tables.append(nights)

    if not tables:
        raise SystemExit(f"No radar files found in {RADAR_DIR}")
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    table = pd.concat(tables)
    table.to_csv(OUTPUT_FILE, index=False)
    print(f"saved {OUTPUT_FILE}")

    print("\nreliable nights per year:")
    table["year"] = table["night"].str[:4]
    print(table.pivot_table(index="radar", columns="year", values="reliable", aggfunc="sum").to_string())


if __name__ == "__main__":
    main()
