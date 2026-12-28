"""The shape of every answer the API gives. FastAPI checks each answer against these."""

from datetime import date
from enum import Enum

from pydantic import BaseModel


class StopShare(str, Enum):
    """How many nights may we stop? Only these values have a tested limit."""

    five = "0.05"
    ten = "0.10"
    fifteen = "0.15"
    twenty = "0.20"
    twenty_five = "0.25"
    thirty = "0.30"


class Weather(BaseModel):
    tailwind: float | None      # m/s, negative is headwind
    rain: float | None          # mm per hour
    temperature: float | None   # degrees Celsius


class Radar(BaseModel):
    predicted: float            # birds per km2
    measured: float


class Night(BaseModel):
    night: date
    stop: bool                  # our advice
    level: float                # predicted: how busy, over all radars together
    busier_than: int            # predicted: busier than x% of nights
    real_busier_than: int       # what the radars measured afterwards
    big: bool                   # really one of the busiest 10%
    result: str                 # caught, false_alarm, missed or quiet
    official_stop: bool         # did the government really stop turbines?
    radars: dict[str, Radar]
    weather: Weather


class Replay(BaseModel):
    year: int
    share: StopShare
    nights: list[Night]


class TrackRecord(BaseModel):
    year: int
    share: StopShare
    nights: int
    big_nights: int
    alarms: int
    caught: int
    missed: int
    false_alarms: int
    official_stops: int         # official stop nights we have radar data for
    official_stops_matched: int


class Forecast(BaseModel):
    in_season: bool
    season_starts: date | None = None
    night: date | None = None
    made_at: str | None = None
    model_version: int | None = None
    stop: bool | None = None
    busier_than: int | None = None
    radars: dict[str, float] | None = None
    weather: Weather | None = None


class Health(BaseModel):
    status: str
    forecast: bool
    replay: bool
    warnings: list[str]         # for example a radar that suddenly counts far too few birds
