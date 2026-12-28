"""Were our forecasts right? Runs every day, after predict_daily.py.

Usage (from the NightFlight folder):
    uv run ml/check_forecasts.py

1. Download what the radars measured, 5 to 20 nights ago (newer data is often not complete)
2. Check every radar: does it suddenly count far too few or too many birds?
3. Put the measured birds next to our forecasts
4. Check the model: is it still better than simply guessing from the date?

Fills  data/live/live_rows.csv   the column "birds"
Writes data/live/status.json     the scores and the warnings, also in /api/health
"""

import json

import pandas as pd

from build_training_table import BIRD_DELAY
from data_cleaning import RADARS, clean_radar
from predict_daily import LIVE_DIR, ROWS_FILE, daily_files, get_season, save_json, save_table
from train import SimpleGuess

LEARNED_FILE = LIVE_DIR / "training_table.csv"
STATUS_FILE = LIVE_DIR / "status.json"

GIVE_UP = 20       # nights: after this we stop waiting for data
MIN_NIGHTS = 7     # a radar needs this many nights before we judge it
FACTOR = 5         # 5 times fewer or more birds than usual is not nature, but a broken radar
JUDGE_NIGHTS = 30  # judge the model on the last 30 checked nights...
MIN_JUDGE = 20     # ...and not before there are 20
WORSE = 1.1        # warn when the model is 10% worse than the simple guess


def measure(radar, first, last):
    """What did this radar really count? One row per night, from first to last."""
    # a night ends the next morning, so we need one more day
    days = pd.date_range(first, pd.Timestamp(last) + pd.Timedelta(days=1))
    paths = daily_files(radar, days)
    if not paths:
        return pd.DataFrame(columns=["night", "birds", "birds_unfiltered"])
    nights = clean_radar(radar, paths)
    return nights[nights["night"].between(first, last)]


def judge_radar(nights, learned, known_fault=False):
    """Compare a radar with what it usually counts around this date."""
    # nights of a radar we do not trust were already emptied, look at the raw counts there
    counts = (nights["birds_unfiltered"] if known_fault else nights["birds"]).dropna()
    if len(counts) < MIN_NIGHTS:
        return "not enough nights"

    middle = pd.to_datetime(nights["night"]).dt.day_of_year.median()
    usual = learned.loc[(learned["day_of_year"] - middle).abs() <= 15, "birds"].median()
    if counts.median() < usual / FACTOR:
        return "far too few birds"
    if counts.median() > usual * FACTOR:
        return "far too many birds"
    return "ok"


def judge_model(rows, learned):
    """The error of the champion and of a simple guess from the date, on the same nights."""
    checked = rows.dropna(subset=["birds"])
    last_nights = sorted(checked["night"].unique())[-JUDGE_NIGHTS:]
    checked = checked[checked["night"].isin(last_nights)]
    if checked.empty:
        return {"nights": 0}
    guess = SimpleGuess().fit(learned).predict(checked)
    return {
        "nights": len(last_nights),
        "last_night": last_nights[-1],
        "error": round(float((checked["champion"] - checked["birds"]).abs().mean()), 2),
        "error_simple_guess": round(float((guess - checked["birds"]).abs().mean()), 2),
    }


def main(today=None):
    today = pd.Timestamp(today or pd.Timestamp.now("UTC").strftime("%Y-%m-%d"))
    if not ROWS_FILE.exists():
        print("no live forecasts to check yet")
        return

    first = (today - pd.Timedelta(days=GIVE_UP)).strftime("%Y-%m-%d")
    last = (today - pd.Timedelta(days=BIRD_DELAY)).strftime("%Y-%m-%d")
    rows = pd.read_csv(ROWS_FILE)
    window = rows[rows["night"].between(first, last)]
    if window.empty:
        print(f"no forecasts between {first} and {last} to check")
        return

    learned = pd.read_csv(LEARNED_FILE)
    first, last = window["night"].min(), window["night"].max()
    before = json.loads(STATUS_FILE.read_text())["radars"] if STATUS_FILE.exists() else {}
    radars, warnings, filled, changed = {}, [], 0, False
    for radar in RADARS:
        measured = measure(radar, first, last)
        measured = measured[measured["night"].map(get_season).notna()]
        known_fault = first >= RADARS[radar].get("faulty_from", "9999")
        state = judge_radar(measured, learned[learned["radar"] == radar], known_fault)
        if state == "not enough nights" and before.get(radar, "").startswith("far"):
            state = before[radar]  # broken until enough new nights prove that it is fine again
        radars[radar] = state
        if state.startswith("far") and not known_fault:
            warnings.append(f"{radar} counts {state}, its data is not used until this is over")
            # it broke some nights before we could notice, so take those nights out again
            broken = (rows["radar"] == radar) & rows["night"].between(first, last)
            changed = changed or rows.loc[broken, "birds"].notna().any()
            rows.loc[broken, "birds"] = None
            continue
        if state == "ok" and known_fault:
            warnings.append(f"{radar} looks normal again, check if faulty_from can be removed")

        birds = measured.dropna(subset=["birds"]).set_index("night")["birds"]
        fill = (rows["radar"] == radar) & rows["birds"].isna() & rows["night"].isin(birds.index)
        if fill.any():
            rows.loc[fill, "birds"] = rows.loc[fill, "night"].map(birds).astype(float)
            filled += int(fill.sum())
    if filled or changed:
        save_table(ROWS_FILE, rows)

    model = judge_model(rows, learned)
    if model["nights"] >= MIN_JUDGE and model["error"] > WORSE * model["error_simple_guess"]:
        warnings.append("the model is now worse than simply guessing from the date")
    save_json(STATUS_FILE, {
        "checked_on": today.strftime("%Y-%m-%d"), "model": model, "radars": radars, "warnings": warnings,
    })
    print(f"checked {filled} new forecasts, last {model['nights']} nights: {model}")
    for warning in warnings:
        print(f"WARNING: {warning}")


if __name__ == "__main__":
    main()
