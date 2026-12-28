"""Train a new model after every migration season, and only use it once it has proven itself.

Usage (from the NightFlight folder):
    uv run ml/retrain.py

Runs every day, but only does something once per season, about three weeks after it ends:
1. Compare: champion and challenger both predicted every night of this season. Who was better?
2. Choose:  the challenger takes over only if it is clearly better, a tie is not enough
3. Learn:   train a new challenger on all old nights plus this season, for the next round

Both models are compared on nights neither of them had seen when predicting.

Changes data/live/champion.joblib, challenger.joblib, training_table.csv
Writes  data/live/history.json   every decision we ever made, and why
"""

import json

import joblib
import numpy as np
import pandas as pd

from build_training_table import AUTUMN, SPRING
from check_forecasts import GIVE_UP, LEARNED_FILE
from predict_daily import (
    CHALLENGER_FILE, CHAMPION_FILE, LIVE_DIR, ROWS_FILE, replace_file, save_json, save_table,
)
from region import MODEL, make_rules
from train import learn, score

HISTORY_FILE = LIVE_DIR / "history.json"
MIN_NIGHTS = 60     # with fewer nights in common we cannot say who is better
CLEARLY = 0.90      # the challenger must win in 90% of the redraws, see how_sure()


def finished_season(today):
    """The last season that is over and completely checked: its name, first and last night."""
    day = pd.Timestamp(today) - pd.Timedelta(days=GIVE_UP + 1)
    if day.month > max(AUTUMN):
        return f"{day.year} autumn", f"{day.year}-08-01", f"{day.year}-11-30"
    if day.month > max(SPRING):
        return f"{day.year} spring", f"{day.year}-02-01", f"{day.year}-05-31"
    return f"{day.year - 1} autumn", f"{day.year - 1}-08-01", f"{day.year - 1}-11-30"


def how_sure(rows):
    """Is the challenger really better, or was it lucky with a few nights?

    Draw the same number of nights again, at random and with repeats, 2000 times. The answer is
    the share of these redraws in which the challenger has the lowest error.
    """
    gain = (rows["champion"] - rows["birds"]).abs() - (rows["challenger"] - rows["birds"]).abs()
    per_night = gain.groupby(rows["night"]).sum().to_numpy()
    draws = np.random.default_rng(42).integers(0, len(per_night), (2000, len(per_night)))
    return float((per_night[draws].sum(axis=1) > 0).mean())


def compare(rows):
    """Score both models on the same nights. Returns the decision and the numbers behind it."""
    both = rows.dropna(subset=["birds", "champion", "challenger"]).reset_index(drop=True)
    nights = both["night"].nunique()
    if nights < MIN_NIGHTS:
        return {"swap": False, "why": f"only {nights} nights to compare", "nights": nights}

    scores = {name: score(both, both[name]) for name in ["champion", "challenger"]}
    sure = how_sure(both)
    caught = {name: round(s["region_caught"]) for name, s in scores.items()}
    if sure < CLEARLY:
        why = "the challenger is not clearly better"
    elif caught["challenger"] < caught["champion"]:
        why = "the challenger has a lower error, but catches fewer big nights"
    else:
        why = "the challenger is clearly better"
    return {
        "swap": why == "the challenger is clearly better",
        "why": why,
        "nights": nights,
        "error": {name: round(s["average_error"], 2) for name, s in scores.items()},
        "big_nights_caught_%": caught,
        "sure_%": round(100 * sure),
    }


def main(today=None):
    today = today or pd.Timestamp.now("UTC").strftime("%Y-%m-%d")
    season, first, last = finished_season(today)
    history = json.loads(HISTORY_FILE.read_text()) if HISTORY_FILE.exists() else []
    rows = pd.read_csv(ROWS_FILE) if ROWS_FILE.exists() else pd.DataFrame(columns=["night", "birds"])
    rows = rows[rows["night"].between(first, last)]
    if season in [h["season"] for h in history] or rows["birds"].notna().sum() == 0:
        print(f"nothing to retrain, the last finished season is {season}")
        return

    # 1 and 2: compare and choose
    champion = joblib.load(CHAMPION_FILE)
    versions = [champion["version"], *[h["new_challenger"] for h in history]]
    decision = {"swap": False, "why": "there was no challenger yet"}
    if CHALLENGER_FILE.exists():
        challenger = joblib.load(CHALLENGER_FILE)
        if challenger["learned_until"] >= first:
            decision["why"] = "the challenger has already seen these nights"
        else:
            decision = compare(rows)
    new_champion = challenger if decision["swap"] else champion

    # 3: learn from the old nights and the new ones
    learned = pd.read_csv(LEARNED_FILE)
    new = rows.dropna(subset=["birds", "tailwind"])[learned.columns]
    learned = pd.concat([learned, new]).drop_duplicates(["night", "radar"]).sort_values(["night", "radar"])
    learned = learned.reset_index(drop=True)
    new_challenger = {
        "version": max(versions) + 1,
        "learned_until": learned["night"].max(),
        "model": learn(MODEL, learned),
        "rules": make_rules(learned),
    }

    # save everything at the end, so a crash halfway changes nothing
    if decision["swap"]:
        replace_file(CHAMPION_FILE, lambda new: joblib.dump(new_champion, new, compress=3))
    replace_file(CHALLENGER_FILE, lambda new: joblib.dump(new_challenger, new, compress=3))
    save_table(LEARNED_FILE, learned)
    save_json(HISTORY_FILE, [*history, {
        "season": season, "decided_on": today, **decision,
        "champion": new_champion["version"], "new_challenger": new_challenger["version"],
        "rows_learned": len(learned),
    }])
    print(f"{season}: {decision['why']}. Champion is now version {new_champion['version']}, "
          f"new challenger version {new_challenger['version']} learned from {len(learned)} rows")


if __name__ == "__main__":
    main()
