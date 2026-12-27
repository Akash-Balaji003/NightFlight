"""Train the model for the live site on all the data we have. Can be run as often as you like.

Usage (from the NightFlight folder):
    uv run ml/train_live.py

The first version gets the label "champion", that is the one the site uses. Later versions get
the label "challenger" and only replace the champion after they have proven to be better.
"""

import logging

import mlflow
import pandas as pd

from build_training_table import TABLE_FILE, WEATHER_MODEL
from region import MODEL, make_rules
from train import EXPERIMENT, LIGHTGBM_SETTINGS, PROJECT_DIR, learn, make_inputs

REGISTERED_NAME = "nightflight"


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    mlflow.set_experiment(EXPERIMENT)
    table = pd.read_csv(TABLE_FILE)

    with mlflow.start_run(run_name="live_model"):
        mlflow.log_params({
            "model": MODEL, "weather_model": WEATHER_MODEL, "train_rows": len(table),
            "first_night": table["night"].min(), "last_night": table["night"].max(),
            **LIGHTGBM_SETTINGS,
        })
        mlflow.log_dict(make_rules(table), "rules.json")
        info = mlflow.sklearn.log_model(
            learn(MODEL, table), name="model", input_example=make_inputs(table).head(3),
            serialization_format="cloudpickle", registered_model_name=REGISTERED_NAME,
        )

    client = mlflow.MlflowClient()
    version = info.registered_model_version
    has_champion = "champion" in client.get_registered_model(REGISTERED_NAME).aliases
    label = "challenger" if has_champion else "champion"
    client.set_registered_model_alias(REGISTERED_NAME, label, version)
    print(f"\nsaved {REGISTERED_NAME} version {version} as {label}, learned from {len(table)} rows")


if __name__ == "__main__":
    main()
