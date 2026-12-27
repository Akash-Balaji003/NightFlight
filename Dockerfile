# One file, two images:
#   docker build --target web   -t nightflight .         the website and the API
#   docker build --target daily -t nightflight-daily .   the job that makes the forecast

# --- build the React site, only the result is kept ---
FROM node:22-slim AS site
WORKDIR /site
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- the tool that installs the Python packages, borrowed during the build only ---
FROM ghcr.io/astral-sh/uv:0.11.32 AS uv

# --- what both images share ---
FROM python:3.13-slim AS base
LABEL org.opencontainers.image.source=https://github.com/Akash-Balaji003/NightFlight
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never \
    PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /app
# do not run as root: a mistake in our code can then never change the system
RUN useradd --uid 1000 --create-home nightflight && mkdir -p data/live && chown -R 1000:1000 data
COPY pyproject.toml uv.lock ./

# --- the website: small, without any machine learning packages ---
FROM base AS web
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    uv sync --frozen --no-install-project --only-group api
COPY backend/ backend/
COPY --from=site /site/dist frontend/dist
USER 1000
EXPOSE 8000
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]

# --- the daily job ---
FROM base AS daily
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    uv sync --frozen --no-install-project --no-dev
COPY ml/ ml/
USER 1000
CMD ["python", "ml/predict_daily.py"]
