"""Run with: uv run pytest ml"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from check_forecasts import judge_radar  # noqa: E402
from retrain import compare, finished_season  # noqa: E402


@pytest.mark.parametrize("today, season", [
    ("2027-06-20", "2026 autumn"),   # spring is over, but its last nights can still come in
    ("2027-06-22", "2027 spring"),
    ("2027-10-10", "2027 spring"),
    ("2027-12-22", "2027 autumn"),
    ("2028-01-15", "2027 autumn"),
    ("2028-04-01", "2027 autumn"),
])
def test_a_season_is_finished_three_weeks_after_its_last_night(today, season):
    assert finished_season(today)[0] == season


def make_rows(champion_error, challenger_error, nights=100):
    """Two radars, with models that are wrong by a given number of birds on average."""
    random = np.random.default_rng(0)
    dates = pd.date_range("2027-08-01", periods=nights).strftime("%Y-%m-%d")
    rows = pd.DataFrame([(n, r) for n in dates for r in ["bejab", "bewid"]], columns=["night", "radar"])
    rows["birds"] = random.gamma(2, 4, len(rows)) + 5
    for name, error in {"champion": champion_error, "challenger": challenger_error}.items():
        rows[name] = rows["birds"] + random.normal(0, error, len(rows))
    return rows


def test_a_clearly_better_challenger_takes_over():
    assert compare(make_rows(champion_error=5, challenger_error=1))["swap"]


def test_a_worse_challenger_does_not():
    assert not compare(make_rows(champion_error=1, challenger_error=5))["swap"]


def test_a_tie_is_not_enough():
    rows = make_rows(champion_error=3, challenger_error=3)
    rows["challenger"] = rows["champion"]
    assert not compare(rows)["swap"]


def test_a_few_nights_are_not_enough():
    decision = compare(make_rows(champion_error=5, challenger_error=1, nights=20))
    assert not decision["swap"] and "only 20 nights" in decision["why"]


@pytest.mark.parametrize("birds, state", [(10, "ok"), (4, "ok"), (1, "far too few birds"), (80, "far too many birds")])
def test_a_broken_radar_is_noticed(birds, state):
    dates = pd.date_range("2027-10-01", periods=10)
    nights = pd.DataFrame({"night": dates.strftime("%Y-%m-%d"), "birds": float(birds), "birds_unfiltered": 0.0})
    learned = pd.DataFrame({"day_of_year": range(260, 290), "birds": 10.0})
    assert judge_radar(nights, learned) == state
