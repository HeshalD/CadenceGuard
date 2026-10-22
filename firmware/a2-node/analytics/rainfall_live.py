"""Live rainfall fetch for Badulla.

Pulls the most recent completed hours from the Open-Meteo forecast API and
merges them into the rainfall store. Run it on a schedule (hourly is enough;
the data is hourly). Archive values replace these later when they arrive.

If the fetch fails the store is left untouched and the weather status is
reported as unavailable. Sensor processing should carry on without rainfall
rather than stop.

Exit code: 0 when rainfall is available afterwards, 1 otherwise.
"""
import argparse
import sys

import requests

import rainfall_store as store


def print_status(status):
    print("\nWeather data availability:")
    print("  available:        ", status["available"])
    print("  latest hour (UTC):", status["latest_timestamp"])
    print("  age (hours):      ", status["age_hours"])
    print("  reason:           ", status["reason"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--past-days",
        type=int,
        default=3,
        help=f"Days of recent history to fetch, 1-{store.MAX_PAST_DAYS} (default 3).",
    )
    args = parser.parse_args()

    print("Fetching recent rainfall for Badulla...")
    print(f"Coordinates: {store.LATITUDE}, {store.LONGITUDE}")

    try:
        _, frame = store.fetch_recent(args.past_days)
    except (requests.RequestException, ValueError) as error:
        print(f"Live rainfall fetch failed: {error}")
        status = store.weather_status()
        print_status(status)
        return 1

    merged = store.save_to_store(frame)

    print(f"Hours received: {len(frame)}")
    print(f"Records in store: {len(merged)}")
    print("\nMost recent hours:")
    print(
        merged[["timestamp", "rain_mm", "precipitation_mm", "data_source"]]
        .tail(6)
        .to_string(index=False)
    )

    status = store.weather_status(merged)
    print_status(status)

    print(
        "\nIMPORTANT: Recent hours are model estimates for approximate "
        "coordinates, not rain gauge readings, and may be revised when the "
        "archive data arrives."
    )

    return 0 if status["available"] else 1


if __name__ == "__main__":
    sys.exit(main())
