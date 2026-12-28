"""Everything that must happen each day. This is what the online job runs.

Usage (from the NightFlight folder):
    uv run ml/daily.py

If one step fails the others still run: a problem with checking old forecasts may never stop
the new one. The job then ends as "failed", so Azure tries again and we can see it.
"""

import traceback

import check_forecasts
import predict_daily
import retrain


def main():
    failed = []
    for step in [predict_daily, check_forecasts, retrain]:
        print(f"--- {step.__name__}")
        try:
            step.main()
        except Exception:
            traceback.print_exc()
            failed.append(step.__name__)
    if failed:
        raise SystemExit(f"failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
