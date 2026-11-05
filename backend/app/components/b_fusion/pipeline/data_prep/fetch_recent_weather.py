"""
fetch_recent_weather.py

Recent DAILY weather for Badulla (6.9934 N, 81.0550 E) for live mode, from the
Open-Meteo Forecast API using `past_days` (0-92). Live mode cannot read weather
from InfluxDB because none is stored there.

Output: data/live/weather_recent.csv  (same columns as badulla_rainfall_1year.csv)
        date, rainfall_mm, temperature_max_c, temperature_min_c, humidity_mean_pct

Notes:
  - `date` is the local (Asia/Colombo) calendar day; live_pipeline maps each UTC bin to it.
  - Recent days come from the forecast API (model analysis), not the archive reanalysis
    used for badulla_rainfall_1year.csv, so values can differ slightly. Today's row is
    partly forecast. Days not in the file are reported as weather_available=false.
  - An existing file is MERGED: new rows replace old rows for the same date, older rows are kept.

Usage:
  python data_prep\\fetch_recent_weather.py              refresh if the file is older than 6 h
  python data_prep\\fetch_recent_weather.py --force      refresh now
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

import argparse
import os
import time

import pandas as pd
import requests

LATITUDE = 6.9934
LONGITUDE = 81.0550
BASE_URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = "Asia/Colombo"
PAST_DAYS = 14                  # API allows 0-92
FORECAST_DAYS = 1               # today only
REFRESH_HOURS = 6
OUTPUT_CSV = DATA / "live" / "weather_recent.csv"

DAILY_VARIABLES = {             # Open-Meteo name -> column (same as badulla_rainfall_1year.csv)
    "precipitation_sum": "rainfall_mm",
    "temperature_2m_max": "temperature_max_c",
    "temperature_2m_min": "temperature_min_c",
    "relative_humidity_2m_mean": "humidity_mean_pct",
}
COLUMNS = ["date"] + list(DAILY_VARIABLES.values())


def parse_response(payload):
    """Open-Meteo JSON -> DataFrame with COLUMNS (date as naive datetime64)."""
    daily = payload["daily"]
    df = pd.DataFrame({"date": pd.to_datetime(daily["time"])})
    for source, column in DAILY_VARIABLES.items():
        df[column] = daily.get(source, [None] * len(df))
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df[COLUMNS]


def fetch(past_days=PAST_DAYS, session=requests):
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "daily": ",".join(DAILY_VARIABLES),
        "past_days": past_days,
        "forecast_days": FORECAST_DAYS,
        "timezone": TIMEZONE,
    }
    response = session.get(BASE_URL, params=params, timeout=30)
    response.raise_for_status()
    return parse_response(response.json())


def merge_with_existing(new, path):
    if path.exists():
        try:
            old = pd.read_csv(path, parse_dates=["date"])
            new = pd.concat([old[~old["date"].isin(new["date"])], new])
        except (ValueError, KeyError, pd.errors.EmptyDataError):
            pass                                    # unreadable old file: replace it
    return new.sort_values("date").reset_index(drop=True)[COLUMNS]


def write_csv(df, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)                           # a reader never sees a half-written file


def is_stale(path, max_age_hours=REFRESH_HOURS, now=None):
    if not path.exists():
        return True
    return ((now or time.time()) - path.stat().st_mtime) > max_age_hours * 3600


def refresh(path=OUTPUT_CSV, force=False, past_days=PAST_DAYS, session=requests):
    """Refresh the weather file if it is stale. Never raises: returns (refreshed, message)."""
    if not force and not is_stale(path):
        return False, "weather file is fresh"
    try:
        df = merge_with_existing(fetch(past_days, session), path)
        write_csv(df, path)
        return True, f"weather refreshed: {len(df)} days, {df['date'].min():%Y-%m-%d} to {df['date'].max():%Y-%m-%d}"
    except Exception as e:                          # network down, API change ...: keep the old file
        return False, f"weather refresh failed ({type(e).__name__}: {e}); keeping existing file"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="refresh even if the file is fresh")
    parser.add_argument("--past-days", type=int, default=PAST_DAYS)
    args = parser.parse_args()
    ok, message = refresh(force=args.force, past_days=args.past_days)
    print(message)
    return 0 if ok or "fresh" in message else 1


if __name__ == "__main__":
    sys.exit(main())
