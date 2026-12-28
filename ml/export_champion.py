"""Take the champion out of MLflow and save it as one file, which the online job can use.

Usage (from the NightFlight folder, after train_live.py):
    uv run ml/export_champion.py

Writes data/live/champion.joblib: the model, its rules (limits and scale) and its version.
They are in one file, so a model can never be used with the rules of another model.
Also copies the training table to data/live, because retrain.py adds new nights to it online.
"""

import logging
import shutil

import joblib
import mlflow

from build_training_table import TABLE_FILE
from predict_daily import CHAMPION_FILE, LIVE_DIR
from train import PROJECT_DIR
from train_live import REGISTERED_NAME


def main():
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    mlflow.set_tracking_uri(f"sqlite:///{PROJECT_DIR / 'mlflow.db'}")
    version = mlflow.MlflowClient().get_model_version_by_alias(REGISTERED_NAME, "champion")
    run = mlflow.get_run(version.run_id)
    champion = {
        "version": int(version.version),
        "learned_until": run.data.params["last_night"],
        "model": mlflow.sklearn.load_model(f"models:/{REGISTERED_NAME}@champion"),
        "rules": mlflow.artifacts.load_dict(f"runs:/{version.run_id}/rules.json"),
    }
    CHAMPION_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(champion, CHAMPION_FILE, compress=3)
    shutil.copyfile(TABLE_FILE, LIVE_DIR / TABLE_FILE.name)
    size = CHAMPION_FILE.stat().st_size / 1000
    print(f"saved {REGISTERED_NAME} version {version.version} to {CHAMPION_FILE} ({size:.0f} kB)")


if __name__ == "__main__":
    main()
