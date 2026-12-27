"""The final exam: learn from every year before 2026 and predict 2026.

Usage (from the NightFlight folder):
    uv run ml/final_exam.py

Only the first attempt is a fair exam. If we change the model because of the 2026 score and
try again, 2026 is no longer unseen. So every attempt is counted and saved in MLflow.
"""

import logging

import mlflow
import pandas as pd

from build_training_table import TABLE_FILE, WEATHER_MODEL
from region import MODEL, make_rules, make_scale, region_level
from train import (
    BIG_SHARE, EXAM_YEAR, EXPERIMENT, LIGHTGBM_SETTINGS, PROJECT_DIR, learn, predict, score, top,
)

RUN_NAME = "final_exam"


def count_attempts():
    runs = mlflow.search_runs(
        experiment_names=[EXPERIMENT],
        filter_string=f"tags.mlflow.runName = '{RUN_NAME}' and attributes.status = 'FINISHED'",
    )
    return len(runs)


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    mlflow.set_experiment(EXPERIMENT)
    attempt = count_attempts() + 1

    table = pd.read_csv(TABLE_FILE)
    year = table["night"].str[:4]
    past = table[year < EXAM_YEAR].reset_index(drop=True)
    exam = table[year == EXAM_YEAR].reset_index(drop=True)

    with mlflow.start_run(run_name=RUN_NAME):
        mlflow.log_params({
            "attempt": attempt, "model": MODEL, "weather_model": WEATHER_MODEL,
            "exam_year": EXAM_YEAR, "train_rows": len(past), "exam_rows": len(exam),
            **LIGHTGBM_SETTINGS,
        })

        predictions = pd.Series(predict(MODEL, learn(MODEL, past), exam), index=exam.index)
        scores = pd.DataFrame({
            "simple_guess": score(exam, learn("simple_guess", past).predict(exam)),
            MODEL: score(exam, predictions),
        })
        errors = scores.loc["average_error"]
        better = 100 * (1 - errors[MODEL] / errors["simple_guess"])
        mlflow.log_metrics({f"exam_{name}": value for name, value in scores[MODEL].items()})
        mlflow.log_metrics({f"exam_guess_{n}": v for n, v in scores["simple_guess"].items()})
        mlflow.log_metric("exam_better_than_guess", better)
        print(f"\nFINAL EXAM, attempt {attempt}, {len(exam)} rows from {EXAM_YEAR}:")
        print(scores.round(1).to_string())
        print(f"average error is {better:.1f}% better than the simple guess")

        # the same year, but with fixed limits from past years, like the live site
        rules = make_rules(past)
        levels = region_level(exam, predictions, rules["scale"])
        real = region_level(exam, exam["birds"], make_scale(exam, exam["birds"]))
        big = top(real, real.index.str[:4], BIG_SHARE)
        print(f"\nas the live site would do it ({len(big)} nights, {big.sum()} big ones):")
        for share, limit in rules["limits"].items():
            alarm = levels > limit
            caught = (alarm & big).sum()
            print(f"  limit for {float(share):4.0%} alarms: {alarm.sum():3} alarms, "
                  f"{caught:2} of {big.sum()} big nights caught")
            name = f"{float(share) * 100:.0f}"
            mlflow.log_metric(f"live_caught_limit_{name}", 100 * caught / big.sum())
            mlflow.log_metric(f"live_alarms_limit_{name}", int(alarm.sum()))
        answers = exam[["radar", "night", "birds"]].assign(predicted=predictions.round(1))
        mlflow.log_text(answers.to_csv(index=False), "exam_predictions.csv")

    if attempt > 1:
        print(f"\nNote: this is attempt {attempt}. Report the score of attempt 1 as the fair exam.")


if __name__ == "__main__":
    main()
