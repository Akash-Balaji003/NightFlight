"""From birds per radar to one level for the whole region, and the alarm limits."""

import numpy as np
import pandas as pd

from train import learn, predict

MODEL = "lightgbm"
ALARM_SHARES = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]


def predict_hidden_years(table):
    """Predict every year with a model that has never seen that year."""
    year = table["night"].str[:4]
    predictions = pd.Series(np.nan, index=table.index)
    for hidden in sorted(year.unique()):
        model = learn(MODEL, table[year != hidden])
        predictions[year == hidden] = predict(MODEL, model, table[year == hidden])
    return predictions


def make_scale(table, birds):
    """What is normal at each radar? Needed to compare radars that count differently."""
    by_radar = np.log1p(birds.clip(lower=0)).groupby(table["radar"])
    return pd.DataFrame({"mean": by_radar.mean(), "std": by_radar.std()}).to_dict("index")


def region_level(table, birds, scale):
    """One number per night for the whole region. 0 is a normal night, 2 is very busy."""
    normal = table["radar"].map(lambda radar: scale[radar]["mean"])
    spread = table["radar"].map(lambda radar: scale[radar]["std"])
    level = (np.log1p(birds.clip(lower=0)) - normal) / spread
    by_night = level.groupby(table["night"])
    return by_night.mean()[by_night.size() >= 2]


def make_rules(table):
    """Everything the live site needs to turn predictions into advice, based on past years."""
    predictions = predict_hidden_years(table)
    scale = make_scale(table, predictions)
    levels = region_level(table, predictions, scale)
    return {
        # stop above this level, for each share of nights we may stop
        "limits": {f"{share:.2f}": float(levels.quantile(1 - share)) for share in ALARM_SHARES},
        "scale": scale,
        # to say "busier than x% of the nights" on the site
        "level_percentiles": [float(v) for v in levels.quantile(np.linspace(0, 1, 101))],
    }


def busier_than(level, rules):
    """Busier than x% of the migration nights in past years."""
    return int(np.searchsorted(rules["level_percentiles"], level).clip(0, 100))
