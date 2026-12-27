"""Put the predictions for the exam year next to what the radars measured, for the site.

Usage (from the NightFlight folder, after final_exam.py):
    uv run ml/make_replay.py

Uses a model that has never seen the exam year. The champion has, so its predictions for
that year would look better than they should.

Writes data/live/replay.json
"""

import json

import pandas as pd

from build_training_table import TABLE_FILE
from data_cleaning import DATA_DIR
from region import MODEL, busier_than, make_rules, make_scale, region_level
from train import BIG_SHARE, EXAM_YEAR, learn, predict, top

REPLAY_FILE = DATA_DIR / "live" / "replay.json"


def main():
    table = pd.read_csv(TABLE_FILE)
    year = table["night"].str[:4]
    past = table[year < EXAM_YEAR].reset_index(drop=True)
    exam = table[year == EXAM_YEAR].reset_index(drop=True)

    exam["predicted"] = predict(MODEL, learn(MODEL, past), exam)
    rules = make_rules(past)
    levels = region_level(exam, exam["predicted"], rules["scale"])
    real = region_level(exam, exam["birds"], make_scale(exam, exam["birds"]))
    big = top(real, real.index.str[:4], BIG_SHARE)
    real_busier_than = (100 * real.rank(pct=True)).round().astype(int)

    nights = []
    for night, rows in exam.groupby("night"):
        if night not in levels:  # only one radar had good data
            continue
        nights.append({
            "night": night,
            "level": round(float(levels[night]), 3),
            "busier_than": busier_than(levels[night], rules),
            "real_busier_than": int(real_busier_than[night]),
            "big": bool(big[night]),
            "radars": {
                row.radar: {"predicted": round(row.predicted, 1), "measured": row.birds}
                for row in rows.itertuples()
            },
            "weather": {
                "tailwind": round(float(rows["tailwind"].mean()), 1),
                "rain": round(float(rows["rain"].mean()), 2),
                "temperature": round(float(rows["temperature"].mean()), 1),
            },
        })

    REPLAY_FILE.parent.mkdir(parents=True, exist_ok=True)
    limits = {share: round(limit, 3) for share, limit in rules["limits"].items()}
    # missing temperatures become null, because NaN is not allowed in JSON
    text = json.dumps({"year": int(EXAM_YEAR), "limits": limits, "nights": nights})
    REPLAY_FILE.write_text(text.replace("NaN", "null"))

    print(f"saved {REPLAY_FILE}: {len(nights)} nights, {sum(n['big'] for n in nights)} big ones")
    for share, limit in limits.items():
        alarms = [n for n in nights if n["level"] > limit]
        print(f"  limit for {float(share):4.0%} alarms: {len(alarms):3} alarms, "
              f"{sum(n['big'] for n in alarms)} big nights caught")


if __name__ == "__main__":
    main()
