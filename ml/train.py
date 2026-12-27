"""Train and compare models, and save every run in MLflow.

Usage (from the NightFlight folder):
    uv add lightgbm scikit-learn mlflow
    uv run ml/train.py
    uv run mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5001

How we compare: hide one year, learn from all the others, predict the hidden year. Repeat for
every year. That gives far more big nights to judge on than one single year.
2026 is the final exam: this script never learns from it and never scores it.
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
EXAM_YEAR = "2026"
BIG_SHARE = 0.10  # a big night is in the busiest 10%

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


def top(values, groups, share):
    """True for the highest values in each group, for example the busiest 10% of every year."""
    return values.groupby(groups).rank(pct=True, method="first") > 1 - share


def score(table, predictions):
    """The scores we compare models on. Every model must use this function."""
    result = table[["radar", "night", "birds"]].assign(predicted=predictions)
    result["year"] = result["night"].str[:4]
    error = (result["predicted"] - result["birds"]).abs()

    # per radar: is this one of the busiest nights of the year at this radar?
    groups = [result["year"], result["radar"]]
    big = top(result["birds"], groups, BIG_SHARE)
    warned = top(result["predicted"], groups, BIG_SHARE)

    # for the region: put every radar on the same scale, then average the radars
    for name in ["birds", "predicted"]:
        log = np.log1p(result[name].clip(lower=0))
        by_radar = log.groupby(result["radar"])
        result[name] = (log - by_radar.transform("mean")) / by_radar.transform("std")
    region = result.groupby("night").agg(
        radars=("radar", "size"), birds=("birds", "mean"), predicted=("predicted", "mean")
    )
    region = region[region["radars"] >= 2]
    year = region.index.str[:4]
    region_big = top(region["birds"], year, BIG_SHARE)

    return {
        "average_error": error.mean(),              # birds per km2, lower is better
        "average_error_big_nights": error[big].mean(),
        "radar_caught": 100 * warned[big].mean(),   # percent of big nights at one radar
        "region_caught": 100 * top(region["predicted"], year, BIG_SHARE)[region_big].mean(),
        "region_caught_warn_20": 100 * top(region["predicted"], year, 0.20)[region_big].mean(),
        "region_big_nights": int(region_big.sum()),
    }


def make_model(name):
    if name == "simple_guess":
        return SimpleGuess()
    if name == "lightgbm":
        return in_log(lgb.LGBMRegressor(**LIGHTGBM_SETTINGS))
    return in_log(RandomForestRegressor(**FOREST_SETTINGS))


def learn(name, train):
    if name == "simple_guess":
        return make_model(name).fit(train)
    return make_model(name).fit(make_inputs(train), train["birds"])


def predict(name, model, table):
    return model.predict(table if name == "simple_guess" else make_inputs(table))


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)  # hide long warnings
    table = pd.read_csv(TABLE_FILE)
    table = table[table["night"].str[:4] < EXAM_YEAR].reset_index(drop=True)
    year = table["night"].str[:4]
    years = sorted(year.unique())
    print(f"{len(table)} rows, hiding one year at a time: {', '.join(years)}")

    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(PROJECT_DIR / "mlruns").as_uri())
    mlflow.set_experiment(EXPERIMENT)

    settings = {"simple_guess": {}, "lightgbm": LIGHTGBM_SETTINGS, "random_forest": FOREST_SETTINGS}
    results = {}
    for name in settings:
        with mlflow.start_run(run_name=name):
            mlflow.log_params({
                "model": name,
                "weather_model": WEATHER_MODEL,
                "years": f"{years[0]}-{years[-1]}",
                "compare": "hide one year at a time",
                "rows": len(table),
                **settings[name],
            })

            predictions = pd.Series(np.nan, index=table.index)
            for hidden in years:
                model = learn(name, table[year != hidden])
                predictions[year == hidden] = predict(name, model, table[year == hidden])
            results[name] = score(table, predictions)
            mlflow.log_metrics(results[name])
            answers = table[["radar", "night", "birds"]].assign(predicted=predictions.round(1))
            mlflow.log_text(answers.to_csv(index=False), "predictions.csv")

            if name != "simple_guess":
                # the model we would really use has learned from every year except the exam year
                model = learn(name, table)
                inputs = make_inputs(table)
                mlflow.sklearn.log_model(
                    model, name="model", input_example=inputs.head(3),
                    serialization_format="cloudpickle",
                )
                importance = pd.Series(model.regressor_.feature_importances_, index=inputs.columns)
                importance = (importance / importance.sum()).sort_values(ascending=False).round(3)
                mlflow.log_dict(importance.to_dict(), "importance.json")

    overview = pd.DataFrame(results).T
    guess = overview.loc["simple_guess", "average_error"]
    overview["better_than_guess_%"] = 100 * (1 - overview["average_error"] / guess)
    print("\nscores over all hidden years:")
    print(overview.round(1).T.to_string())


if __name__ == "__main__":
    main()