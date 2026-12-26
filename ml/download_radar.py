"""Download the monthly radar files from Aloft (about 4 GB in total).

Usage (from the NightFlight folder):
    uv run ml/download_radar.py

Safe to stop and start again: files you already have are skipped.
"""

import time
import xml.etree.ElementTree as ET

import requests

from data_cleaning import RADAR_DIR, RADARS

BUCKET_URL = "https://aloftdata.s3-eu-west-1.amazonaws.com"
YEARS = range(2021, 2027)  # weather forecasts to train with do not go back further


def get(url, params=None):
    """Download something, with a few tries because the internet is not perfect."""
    for attempt in range(1, 5):
        try:
            response = requests.get(url, params=params, timeout=120)
            response.raise_for_status()
            return response.content
        except requests.RequestException as error:
            if attempt == 4:
                raise
            print(f"  problem ({error}), trying again")
            time.sleep(5 * attempt)


def list_files(radar, year):
    """Ask Aloft which monthly files exist. Returns (path in the bucket, size in bytes)."""
    prefix = f"baltrad/monthly/{radar}/{year}/"
    root = ET.fromstring(get(BUCKET_URL, {"list-type": 2, "prefix": prefix}))
    return [
        (item.find("{*}Key").text, int(item.find("{*}Size").text))
        for item in root.findall("{*}Contents")
        if item.find("{*}Key").text.endswith(".csv.gz")
    ]


def main():
    todo = []
    for radar in RADARS:
        for year in YEARS:
            for key, size in list_files(radar, year):
                path = RADAR_DIR / radar / key.split("/")[-1]
                # a different size means the file is incomplete, or Aloft has added new days
                if not path.exists() or path.stat().st_size != size:
                    todo.append((key, size, path))

    print(f"{len(todo)} files to download, {sum(size for _, size, _ in todo) / 1e9:.1f} GB")
    for number, (key, size, path) in enumerate(todo, start=1):
        print(f"[{number}/{len(todo)}] {path.name} ({size / 1e6:.0f} MB)", flush=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        # write to a temporary name first, so a half file never looks finished
        unfinished = path.with_name(path.name + ".part")
        unfinished.write_bytes(get(f"{BUCKET_URL}/{key}"))
        unfinished.replace(path)
    print("done")


if __name__ == "__main__":
    main()