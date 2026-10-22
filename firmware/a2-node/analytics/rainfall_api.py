"""Backfill historical hourly rainfall for Badulla from the Open-Meteo archive.

By default the date range is taken from the sensor timeline. Pass --start and
--end (YYYY-MM-DD, UTC) to backfill any other range.
"""
import argparse
from pathlib import Path

import pandas as pd

import rainfall_store as store

BASE_DIR = Path(__file__).resolve().parent.parent

SENSOR_FILE = BASE_DIR / "data" / "synthetic_sensor_data.csv"


def sensor_date_range():
    if not SENSOR_FILE.exists():
        raise FileNotFoundError(
            f"Sensor timeline not found: {SENSOR_FILE}. "
            "Pass --start and --end instead."
        )

    sensor = pd.read_csv(SENSOR_FILE, parse_dates=["timestamp"])

    if sensor.empty or sensor["timestamp"].isna().any():
        raise ValueError("Sensor dataset has missing or invalid timestamps.")

    timestamps = pd.to_datetime(sensor["timestamp"], utc=True)
    return timestamps.min().strftime("%Y-%m-%d"), timestamps.max().strftime("%Y-%m-%d")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", help="First date, YYYY-MM-DD (UTC).")
    parser.add_argument("--end", help="Last date, YYYY-MM-DD (UTC).")
    args = parser.parse_args()

    if args.start and args.end:
        start_date, end_date = args.start, args.end
    elif args.start or args.end:
        parser.error("Pass both --start and --end, or neither.")
    else:
        start_date, end_date = sensor_date_range()

    # The archive trails real time, so ask only for dates it can serve.
    # The most recent days come from rainfall_live.py.
    latest_archive = (
        pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=store.ARCHIVE_DELAY_DAYS)
    ).strftime("%Y-%m-%d")

    if end_date > latest_archive:
        print(
            f"Archive data is about {store.ARCHIVE_DELAY_DAYS} days behind; "
            f"limiting end date {end_date} to {latest_archive}. "
            "Use rainfall_live.py for the most recent hours."
        )
        end_date = latest_archive

    if start_date > end_date:
        raise ValueError(
            f"Nothing to fetch from the archive: {start_date} is after {end_date}."
        )

    print("Requesting historical rainfall for Badulla...")
    print(f"Coordinates: {store.LATITUDE}, {store.LONGITUDE}")
    print(f"Date range: {start_date} to {end_date}")

    payload, frame = store.fetch_archive(start_date, end_date)
    merged = store.save_to_store(frame)

    print("\nHistorical rainfall retrieval completed.")
    print(f"Records received: {len(frame)}")
    print(f"Records in store: {len(merged)}")
    print(f"Store file: {store.STORE_FILE}")

    print("\nReturned location metadata:")
    print("Latitude used:", payload.get("latitude"))
    print("Longitude used:", payload.get("longitude"))
    print("Grid-cell elevation:", payload.get("elevation"), "m")

    print("\nFirst five records:")
    print(frame.head().to_string(index=False))

    print("\nRainfall summary:")
    print(frame[["rain_mm", "precipitation_mm"]].describe())

    print(
        "\nIMPORTANT: These are historical weather estimates for "
        "approximate coordinates, not measurements from a rain gauge "
        "at your plantation. The rainfall data is hourly."
    )


if __name__ == "__main__":
    main()
