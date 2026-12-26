"""Score our cleaning against data that researchers cleaned by hand (autumn 2016).

Usage (from the NightFlight folder):
    uv run ml/check_cleaning.py

Answer key: https://zenodo.org/records/3405904 (CC BY 4.0)
"""

import json

import pandas as pd

from data_cleaning import (
    DATA_DIR, MIN_GOOD_SHARE, RADARS, birds_per_km2, clean_radar, get_weather, is_dark,
    load_radar, night_of,
)

REFERENCE_DIR = DATA_DIR / "reference"


def load_researchers(radar, dark_hours):
    """Their birds per night. They saved removed moments as 0, so 0 means "removed"."""
    data = json.loads((REFERENCE_DIR / f"dc_{radar}.json").read_text())
    times = pd.to_datetime(data["time"], format="%d-%b-%Y %H:%M:%S", utc=True)
    birds = pd.Series(data["denss"], index=times, dtype=float)
    birds = birds[birds.index.floor("h").isin(dark_hours)]
    kept = birds.where(birds > 0)
    nights = kept.groupby(night_of(kept.index)).agg(["mean", lambda x: x.notna().mean()])
    nights.columns = ["researchers", "kept_share"]
    nights.loc[nights["kept_share"] < MIN_GOOD_SHARE, "researchers"] = None
    # the first and last night are cut in half in their file
    return nights["researchers"].iloc[1:-1]


def main():
    for radar in RADARS:
        paths = sorted((REFERENCE_DIR / "uncleaned").glob(f"{radar}_*.csv.gz"))
        if not paths:
            print(f"\n{radar}: no answer key here, skipped")
            continue
        weather = pd.concat([get_weather(radar, p.name.split("_")[2][:6]) for p in paths])
        weather = weather[~weather.index.duplicated()].sort_index()
        dark_hours = weather.index[is_dark(weather)]

        table = load_researchers(radar, dark_hours).to_frame()
        raw = pd.concat([birds_per_km2(load_radar(p), skip_lowest=False) for p in paths])
        raw = raw[raw.index.floor("h").isin(dark_hours)]
        table["uncleaned"] = raw.groupby(night_of(raw.index)).mean()
        for name, skip in {"ours_all_layers": False, "ours_skip_lowest": True}.items():
            table[name] = clean_radar(radar, paths, skip_lowest=skip).set_index("night")["birds"]

        print(f"\n===== {radar} =====")
        print(table.round(1).to_string(na_rep="removed"))

        ours_kept, theirs_kept = table["ours_all_layers"].notna(), table["researchers"].notna()
        print(f"\nsame decision (keep or remove): {(ours_kept == theirs_kept).sum()} of {len(table)} nights")
        both = table[ours_kept & theirs_kept]
        print(f"average distance from the researchers, on the {len(both)} nights both keep:")
        for name in ["uncleaned", "ours_all_layers", "ours_skip_lowest"]:
            print(f"  {name:17} {(both[name] - both['researchers']).abs().mean():.1f} birds per km2")


if __name__ == "__main__":
    main()