"""Run with: uv run --group api pytest backend"""

import json

import pytest
from fastapi.testclient import TestClient

from backend import storage
from backend.app import app

WEATHER = {"tailwind": 1.5, "rain": 0.0, "temperature": None}
RADARS = {"bejab": {"predicted": 9.0, "measured": 11.0}}


def night(day, level, big):
    return {"night": day, "level": level, "busier_than": 50, "real_busier_than": 60,
            "big": big, "radars": RADARS, "weather": WEATHER}


REPLAY = {
    "year": 2026,
    "limits": {"0.05": 2.0, "0.10": 1.0, "0.15": 0.9, "0.20": 0.5, "0.25": 0.3, "0.30": 0.1},
    "nights": [
        night("2026-10-17", 1.5, True),    # alarm and big: caught, also an official stop
        night("2026-10-18", 1.2, False),   # alarm but not big: false alarm
        night("2026-10-19", 0.7, True),    # no alarm but big: missed (caught at 20%)
        night("2026-10-20", -1.0, False),  # quiet
    ],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LIVE_DIR", tmp_path)
    (tmp_path / "replay.json").write_text(json.dumps(REPLAY))
    (tmp_path / "forecast.json").write_text(
        json.dumps({"in_season": False, "season_starts": "2027-02-01"})
    )
    return TestClient(app)


def test_each_night_gets_the_right_result(client):
    nights = client.get("/api/replay").json()["nights"]
    assert [n["result"] for n in nights] == ["caught", "false_alarm", "missed", "quiet"]
    assert [n["official_stop"] for n in nights] == [True, False, False, False]


def test_track_record_adds_up(client):
    record = client.get("/api/track-record").json()
    assert (record["alarms"], record["caught"], record["false_alarms"]) == (2, 1, 1)
    assert record["caught"] + record["missed"] == record["big_nights"] == 2
    assert (record["official_stops"], record["official_stops_matched"]) == (1, 1)


def test_more_stops_catch_more_nights(client):
    record = client.get("/api/track-record", params={"share": "0.20"}).json()
    assert (record["alarms"], record["caught"], record["missed"]) == (3, 2, 0)


def test_limits_gives_all_six_and_never_catches_less(client):
    records = client.get("/api/limits").json()
    assert [r["share"] for r in records] == ["0.05", "0.10", "0.15", "0.20", "0.25", "0.30"]
    caught = [r["caught"] for r in records]
    assert caught == sorted(caught)
    assert records[1] == client.get("/api/track-record").json()


def test_one_night(client):
    assert client.get("/api/replay/2026-10-17").json()["stop"] is True
    assert client.get("/api/replay/2026-07-01").status_code == 404


@pytest.mark.parametrize("url", [
    "/api/replay?share=0.99", "/api/track-record?share=hello", "/api/replay/not-a-date",
])
def test_wrong_input_is_refused(client, url):
    assert client.get(url).status_code == 422


def test_forecast_outside_the_season(client):
    answer = client.get("/api/forecast").json()
    assert answer["in_season"] is False and answer["season_starts"] == "2027-02-01"


def test_missing_data_gives_a_clear_error(client, tmp_path):
    (tmp_path / "forecast.json").unlink()
    assert client.get("/api/forecast").status_code == 503
    assert client.get("/api/health").json()["status"] == "missing data"


def test_new_data_is_picked_up_without_a_restart(client, tmp_path):
    client.get("/api/forecast")
    (tmp_path / "forecast.json").write_text(json.dumps({"in_season": True, "stop": True}))
    assert client.get("/api/forecast").json()["stop"] is True


def test_security_headers(client):
    headers = client.get("/api/health").headers
    assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in headers["content-security-policy"]


def test_errors_are_not_cached(client):
    assert "max-age" in client.get("/api/replay").headers["cache-control"]
    assert "max-age" not in client.get("/api/replay/2026-07-01").headers.get("cache-control", "")


def test_health_shows_the_warnings_of_the_daily_check(client, tmp_path):
    assert client.get("/api/health").json()["warnings"] == []
    (tmp_path / "status.json").write_text(json.dumps({"warnings": ["nldhl counts far too few birds"]}))
    assert client.get("/api/health").json()["warnings"] == ["nldhl counts far too few birds"]
