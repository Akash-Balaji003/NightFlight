"""Train and compare models, and save every run in MLflow.

Usage (from the NightFlight folder):
    uv add lightgbm scikit-learn mlflow
    uv run ml/train.py
    uv run mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5001

Learn from 2021-2024, compare on 2025. 2026 is the final exam, this script never scores it.
"""

import logging

import lightgbm as lgb
import mlflow
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import RandomForestRegressor

from build_training_table import TABLE_FILE, WEATHER_MODEL
from data_cleaning import DATA_DIR, RADARS

PROJECT_DIR = DATA_DIR.parent
EXPERIMENT = "nightflight"
TRAIN_YEARS = ["2021", "2022", "2023", "2024"]
COMPARE_YEARS = ["2025"]
WARN_SHARE = 0.10  # we may warn on 10% of the nights

LIGHTGBM_SETTINGS = {
    "n_estimators": 400,       # how many small trees
    "learning_rate": 0.03,     # how much each tree may correct
    "num_leaves": 15,          # small trees, because we only have a few thousand rows
    "min_child_samples": 20,   # every rule must be based on at least 20 nights
    "subsample": 0.8,          # each tree sees 80% of the nights...
    "subsample_freq": 1,
    "colsample_bytree": 0.8,   # ...and 80% of the columns
    "importance_type": "gain",  # report how much each column really helps
    "random_state": 42,
    "verbose": -1,
}
FOREST_SETTINGS = {
    "n_estimators": 500,
    "min_samples_leaf": 5,
    "max_features": 0.5,
    "random_state": 42,
    "n_jobs": -1,
}


def make_inputs(table):
    """The columns the model may see, as numbers. The answer and the date are left out."""
    inputs = table.drop(columns=["birds", "night", "radar", "season"])
    inputs["is_autumn"] = (table["season"] == "autumn").astype(int)
    for radar in RADARS:
        inputs[f"is_{radar}"] = (table["radar"] == radar).astype(int)
    return inputs.astype(float)


class SimpleGuess:
    """What is normal at this radar around this date? The middle night, 10 days either way."""

    def fit(self, table):
        self.past = table
        return self

    def predict(self, table):
        guesses = []
        for radar, day in zip(table["radar"], table["day_of_year"]):
            past = self.past[self.past["radar"] == radar]
            guesses.append(past.loc[(past["day_of_year"] - day).abs() <= 10, "birds"].median())
        return np.array(guesses)


def in_log(model):
    """Learn on a log scale, so a few huge nights do not decide everything."""
    return TransformedTargetRegressor(model, func=np.log1p, inverse_func=np.expm1)


def score(table, predictions):
    """The scores we compare models on. Every model must use this function."""
    result = table[["radar", "night", "birds"]].assign(predicted=predictions)
    by_radar = result.groupby("radar")
    big = by_radar["birds"].rank(pct=True) > 1 - WARN_SHARE
    warned = by_radar["predicted"].rank(pct=True, method="first") > 1 - WARN_SHARE
    error = (result["predicted"] - result["birds"]).abs()
    return {
        "average_error": error.mean(),                  # birds per km2, lower is better
        "average_error_big_nights": error[big].mean(),
        "big_nights_caught": 100 * warned[big].mean(),  # percent, guessing blindly gives about 10
    }


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)  # hide long warnings
    table = pd.read_csv(TABLE_FILE)
    year = table["night"].str[:4]
    train = table[year.isin(TRAIN_YEARS)]
    compare = table[year.isin(COMPARE_YEARS)]
    print(f"learn from {len(train)} rows, compare on {len(compare)} rows")

    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(PROJECT_DIR / "mlruns").as_uri())
    mlflow.set_experiment(EXPERIMENT)

    models = {
        "simple_guess": (SimpleGuess(), {}),
        "lightgbm": (in_log(lgb.LGBMRegressor(**LIGHTGBM_SETTINGS)), LIGHTGBM_SETTINGS),
        "random_forest": (in_log(RandomForestRegressor(**FOREST_SETTINGS)), FOREST_SETTINGS),
    }

    results = {}
    for name, (model, settings) in models.items():
        with mlflow.start_run(run_name=name):
            mlflow.log_params({
                "model": name,
                "weather_model": WEATHER_MODEL,
                "train_years": f"{TRAIN_YEARS[0]}-{TRAIN_YEARS[-1]}",
                "compare_years": "-".join(COMPARE_YEARS),
                "train_rows": len(train),
                **settings,
            })

            if name == "simple_guess":
                predictions = model.fit(train).predict(compare)
            else:
                inputs = make_inputs(train)
                model.fit(inputs, train["birds"])
                predictions = model.predict(make_inputs(compare))
                mlflow.sklearn.log_model(
                    model, name="model", input_example=inputs.head(3),
                    serialization_format="cloudpickle",
                )
                importance = pd.Series(model.regressor_.feature_importances_, index=inputs.columns)
                importance = (importance / importance.sum()).sort_values(ascending=False).round(3)
                mlflow.log_dict(importance.to_dict(), "importance.json")

            results[name] = score(compare, predictions)
            mlflow.log_metrics(results[name])
            answers = compare[["radar", "night", "birds"]].assign(predicted=predictions.round(1))
            mlflow.log_text(answers.to_csv(index=False), "predictions.csv")

        if name != "simple_guess":
            print(f"\n{name}, most used columns:")
            print(importance.head(8).to_string())

    overview = pd.DataFrame(results).T
    overview["better_than_guess_%"] = (
        100 * (1 - overview["average_error"] / overview.loc["simple_guess", "average_error"])
    )
    print(f"\nscores on {'-'.join(COMPARE_YEARS)}:")
    print(overview.round(1).to_string())


if __name__ == "__main__":
    main()