"""Look at one monthly radar file and turn it into birds per night.

Usage (from the NightFlight folder):
    python ml/data_preprocessing.py
    python ml/data_preprocessing.py data/raw/radar/bejab/bejab_vpts_202610.csv.gz

Needs: pip install pandas
"""

import sys
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DEFAULT_FILE = "bejab_vpts_202610.csv*"  # finds .csv and .csv.gz

LAYER_KM = 0.2       # every height layer is 200 m thick
NIGHT_START = 17     # UTC
NIGHT_END = 5        # UTC, this hour is included


def load_radar_file(path):
    """Read only the columns we need. pandas opens .gz files by itself."""
    df = pd.read_csv(path, usecols=["datetime", "height", "dens"])
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    return df


def average_scans(df):
    """Some radars save several scans under the same time. Average them, or birds are counted twice or more."""
    return df.groupby(["datetime", "height"], as_index=False)["dens"].mean()


def birds_per_km2(df):
    """Add up the layers: birds above one square kilometre at each moment."""
    total = df.groupby("datetime")["dens"].sum(min_count=1) * LAYER_KM
    return total.dropna().rename("birds")


def only_night(birds):
    """Drop the daytime scans."""
    hour = birds.index.hour
    return birds[(hour >= NIGHT_START) | (hour <= NIGHT_END)]


def nightly(birds):
    """One row per night. A night is named after the evening it starts on."""
    # 02:00 on 18 October belongs to the night of 17 October
    night = (birds.index - pd.Timedelta(hours=NIGHT_END + 1)).date
    table = birds.groupby(night).agg(average="mean", highest="max", moments="count")
    table.index.name = "night"
    return table.round(1)


def find_file():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    found = sorted(DATA_DIR.rglob(DEFAULT_FILE))
    if not found:
        sys.exit(f"No file called {DEFAULT_FILE} found in {DATA_DIR}")
    return found[0]


def main():
    path = find_file()
    raw = load_radar_file(path)

    print(f"\n1. RAW FILE: {path.name}")
    print(raw.head(9).to_string(index=False))
    print(f"\nrows:          {len(raw):,}")
    print(f"from / to:     {raw['datetime'].min()}  /  {raw['datetime'].max()}")
    print(f"height layers: {raw['height'].nunique()}, from {raw['height'].min()} to {raw['height'].max()} m")
    print(f"empty counts:  {raw['dens'].isna().sum():,}")
    print(f"scans saved under the same time: {raw.groupby(['datetime', 'height']).size().max()}")

    clean = average_scans(raw)
    birds = only_night(birds_per_km2(clean))
    nights = nightly(birds)

    moment = birds.idxmax()
    layers = clean[(clean["datetime"] == moment) & (clean["height"] <= 2000)]
    print(f"\n2. BUSIEST NIGHT MOMENT: {moment}, {birds.max():.0f} birds per km2")
    print(layers[["height", "dens"]].round(1).to_string(index=False))

    print("\n3. BIRDS PER NIGHT (birds per km2)")
    print(nights.to_string())
    print("\n4. FIVE BUSIEST NIGHTS")
    print(nights.sort_values("average", ascending=False).head(5).to_string())


if __name__ == "__main__":
    main()