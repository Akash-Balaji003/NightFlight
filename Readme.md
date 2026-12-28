# NightFlight

**Forecasts nightly bird migration two days ahead, and advises when wind turbines in the North Sea should stop.**

**[Open the live site](https://nightflight.orangegrass-08ca9e13.austriaeast.azurecontainerapps.io)** (it sleeps when nobody visits, so the first load can take a few seconds)

[![NightFlight](nightflight.jpg)](https://nightflight.orangegrass-08ca9e13.austriaeast.azurecontainerapps.io)

In 2026, a year the model had never seen, it caught **14 of the 21 biggest migration nights** by stopping the turbines on 28 of 206 nights.

## Why

Every spring and autumn, millions of birds cross the North Sea at night, right through the wind farms. On a few nights the traffic is enormous. The Dutch government stops the turbines on such nights, but it has to decide about two days ahead, because the power grid needs time to prepare.

A turbine that stands still saves birds, but makes no electricity. So the question is not "are there birds?" but **"is this one of the few nights worth stopping for?"**

NightFlight answers that with open data only, runs by itself every day, and shows how often it was right.

## How it works

```mermaid
flowchart LR
    R[Bird counts from<br/>4 weather radars] --> C[Clean] --> T[Training table<br/>5,787 rows]
    W[Weather forecasts<br/>from 3 days before] --> T
    T --> M[LightGBM<br/>tracked in MLflow]
    M --> D

    subgraph Azure
        D[Daily job:<br/>predict, check, retrain] --> F[(Shared folder)]
        F --> A[FastAPI + React]
    end
    A --> V[Visitor]
```

**What goes in:** the weather forecast (tailwind, rain, temperature, clouds) at the radars and in the areas where the birds take off, the number of birds a few nights earlier, and the time of year.

**What comes out:** the number of birds per km² in the air that night, for each of the four radars.

**From forecast to advice:** the forecasts are combined into one level for the whole region. If that level is above a limit, the advice is to stop. The limit comes from past years, for example the level that only 10% of nights went above. The model predicts birds, the limit is a choice about how much electricity we are willing to give up.

## Results

The model was tested once on 2026, after all choices were final. The baseline is a simple seasonal guess: what is normal at this radar around this date?

| Test on 2026                                            | Seasonal baseline | NightFlight |
| ------------------------------------------------------- | ----------------- | ----------- |
| Average error (birds per km²)                           | 4.6               | **3.6**     |
| Biggest nights caught, warning on exactly 10% of nights | 19%               | **52%**     |
| Biggest nights caught, warning on exactly 20% of nights | 29%               | **81%**     |

A "biggest night" is one of the busiest 10% of the year, as measured by the radars.

On a real morning nobody knows how busy the rest of the year will be, so the live site uses limits from past years. This is what they would have done in 2026:

| Limit   | Nights stopped (of 206) | Biggest nights caught (of 21) |
| ------- | ----------------------- | ----------------------------- |
| 5%      | 15                      | 7                             |
| **10%** | **28**                  | **14**                        |
| 20%     | 59                      | 19                            |
| 30%     | 81                      | 21                            |

With the 10% limit, half of the 28 stops were on one of the 21 biggest nights. Most of the others were still busier than a typical night.

The same method, tested on 2019 to 2025 by hiding one year at a time, catches 50% of the biggest nights against 25% for the baseline.

**Why not accuracy?** Because 90% of the nights are not big. A model that never warns would be 90% accurate and completely useless.

## It keeps checking itself

The daily job does more than predict:

1. **Predict** the night two days ahead. The first prediction for a night is saved and never changed.
2. **Check** older forecasts against what the radars measured. It warns if a radar suddenly counts five times fewer or more birds than usual, or if the model gets worse than the seasonal baseline.
3. **Retrain** once after every migration season. The new model, the challenger, first predicts a whole season in silence next to the current champion. It only takes over if it is clearly better on nights neither had seen.

I tested this loop by replaying all of 2026 day by day. When I hid the fact that both Dutch radars have been faulty since June 2026, it found out by itself and left their data out.

## How this differs from the official model

The Dutch start/stop procedure uses a [model from the University of Amsterdam](https://doi.org/10.1111/1365-2664.14651) together with a team of bird experts. NightFlight is an independent student project, not a replacement.

|                    | University of Amsterdam              | NightFlight                                 |
| ------------------ | ------------------------------------ | ------------------------------------------- |
| Measures           | bird radar at sea, near the turbines | open weather radars on land                 |
| Predicts           | every hour                           | every night                                 |
| Learned from       | weather that really happened         | weather forecasts, as they were at the time |
| "Many birds" means | above a fixed number of birds        | the busiest 10% of the year                 |
| Decision           | together with experts                | automatic, with a public track record       |

These differences mean that the scores **cannot be compared directly**. A fair comparison needs the same nights and the same radar.

## Limits

- The radars stand on land. I assume that birds over the nearby sea behave the same way.
- They count birds at all heights, not only at the height of the blades.
- Public data of both Dutch radars has been faulty since 29 June 2026, so autumn 2026 is judged on the two Belgian ones.
- The model predicts the very biggest nights too low. That is why the advice looks at how busy a night is compared to others, not at the exact number.

## Built with

| Part             | Tools                                               |
| ---------------- | --------------------------------------------------- |
| Machine learning | Python, pandas, LightGBM, scikit-learn, MLflow      |
| API              | FastAPI, Pydantic, pytest                           |
| Website          | React, TypeScript, Vite                             |
| Online           | Docker, Azure Container Apps, Bicep, GitHub Actions |

Every push is tested, built into two Docker images and put online automatically. GitHub logs in to Azure without a stored password.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) and Node 22. On a Mac, also run `brew install libomp`.

```bash
# 1. data (about 5 GB) and model
uv run ml/download_radar.py
uv run ml/data_cleaning.py
uv run ml/download_weather_data.py
uv run ml/build_training_table.py
uv run ml/train.py              # compare models, results in MLflow
uv run ml/final_exam.py         # the one test on 2026, it counts how often you run it
uv run ml/make_replay.py        # the 2026 replay on the site
uv run ml/train_live.py         # train the live model
uv run ml/export_champion.py
uv run ml/predict_daily.py

# 2. API, in one terminal
uv run --group api uvicorn backend.app:app --reload --port 8005

# 3. website, in another terminal
cd frontend && npm install && npm run dev
```

Tests: `uv run --group api pytest backend ml`

## Folders

```
ml/          download, clean, train, predict, check and retrain
backend/     the API, it only reads saved results
frontend/    the website
infra/       everything in Azure, described in one file
```

## Data and thanks

- Bird counts: [Aloft](https://aloftdata.eu), made from European weather radars ([Desmet et al., 2025](https://doi.org/10.1038/s41597-025-04641-5))
- Weather: [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use
- Official stop nights: [Noordzeeloket](https://www.noordzeeloket.nl/en/functions-and-use/offshore-wind-energy/start-stop/)
- Official model: Bradarić et al. (2024), _Journal of Applied Ecology_

Built by Akash Balaji, MSc Artificial Intelligence, University of Amsterdam.
