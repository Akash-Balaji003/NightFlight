"""The NightFlight API. It only reads saved predictions, it never runs the model itself.

Usage (from the NightFlight folder):
    uv run --group api uvicorn backend.app:app --reload --port 8005
Then open http://localhost:8005/docs
"""

from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import storage
from backend.models import Forecast, Health, Night, Replay, StopShare, TrackRecord

SITE_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"

# the browser may only load scripts, fonts and images from our own address
CONTENT_POLICY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)

app = FastAPI(
    title="NightFlight",
    description="Forecasts nightly bird migration two days ahead for North Sea wind farms.",
    version="1.0.0",
)
app.add_middleware(GZipMiddleware, minimum_size=1000)  # send large answers compressed


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"        # do not guess file types
    response.headers["X-Frame-Options"] = "DENY"                  # nobody may put us in a frame
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=31536000"  # always use https
    if not request.url.path.startswith("/docs"):  # the docs page loads its script from elsewhere
        response.headers["Content-Security-Policy"] = CONTENT_POLICY
    if request.url.path.startswith("/api/") and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=300"  # new data comes once a day
    elif request.url.path.startswith("/assets/"):  # a new version always gets a new name
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif not request.url.path.startswith("/api/"):  # always check for a new version of the page
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(storage.DataMissing)
async def data_missing(request: Request, error: storage.DataMissing):
    return JSONResponse(
        {"detail": f"{error} is not available yet"},
        status_code=503,
        headers={"Cache-Control": "no-store"},
    )


def judge(night, limit, stops):
    """Compare our advice for one night with what really happened."""
    stop = night["level"] > limit
    if stop:
        result = "caught" if night["big"] else "false_alarm"
    else:
        result = "missed" if night["big"] else "quiet"
    return {**night, "stop": stop, "result": result, "official_stop": night["night"] in stops}


def judged_nights(share):
    replay = storage.replay()
    limit = replay["limits"][share.value]
    stops = storage.official_stops()
    return replay["year"], [judge(night, limit, stops) for night in replay["nights"]]


@app.get("/api/health")
def health() -> Health:
    """Is the site working, and does it have data?"""
    found = {}
    for name in ["forecast", "replay"]:
        try:
            getattr(storage, name)()
            found[name] = True
        except storage.DataMissing:
            found[name] = False
    return Health(
        status="ok" if all(found.values()) else "missing data",
        warnings=storage.status()["warnings"],
        **found,
    )


@app.get("/api/forecast")
def forecast() -> Forecast:
    """The newest prediction, or when the next season starts."""
    return Forecast(**storage.forecast())


@app.get("/api/replay")
def replay(share: StopShare = StopShare.ten) -> Replay:
    """Every night of the exam year: our advice next to what the radars measured."""
    year, nights = judged_nights(share)
    return Replay(year=year, share=share, nights=nights)


@app.get("/api/replay/{night}")
def replay_night(night: date, share: StopShare = StopShare.ten) -> Night:
    """One night, for example 2026-10-17."""
    _, nights = judged_nights(share)
    for one in nights:
        if one["night"] == night.isoformat():
            return Night(**one)
    raise HTTPException(404, "No radar data for this night, or it is outside the season")


def make_record(share):
    """Count how often we were right with one limit."""
    year, nights = judged_nights(share)
    results = [night["result"] for night in nights]
    official = [night for night in nights if night["official_stop"]]
    return TrackRecord(
        year=year,
        share=share,
        nights=len(nights),
        big_nights=sum(night["big"] for night in nights),
        alarms=sum(night["stop"] for night in nights),
        caught=results.count("caught"),
        missed=results.count("missed"),
        false_alarms=results.count("false_alarm"),
        official_stops=len(official),
        official_stops_matched=sum(night["stop"] for night in official),
    )


@app.get("/api/track-record")
def track_record(share: StopShare = StopShare.ten) -> TrackRecord:
    """How often were we right, if turbines may stop on this share of the nights?"""
    return make_record(share)


@app.get("/api/limits")
def limits() -> list[TrackRecord]:
    """The track record of all six limits, to compare them."""
    return [make_record(share) for share in StopShare]


# the dashboard is served by the same app, so there is one address and one container
if SITE_DIR.exists():
    app.mount("/", StaticFiles(directory=SITE_DIR, html=True), name="site")
