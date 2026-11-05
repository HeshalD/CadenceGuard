"""
fetch_badulla_rainfall.py

Pulls 1 year of historical daily rainfall (and a few related weather
variables) for Badulla, Sri Lanka, from the Open-Meteo Historical
Weather API (free, no API key needed).

Output: badulla_rainfall_1year.csv
Columns: date, rainfall_mm, temperature_max_c, temperature_min_c, humidity_mean_pct

This is meant to be the "real data" component of Component B's pipeline,
used alongside synthetic mechanical/water-quality sensor data.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

import requests
import pandas as pd
from datetime import date, timedelta

# ---- Config ----
LATITUDE = 6.9934   # Badulla, Sri Lanka
LONGITUDE = 81.0550
END_DATE = date.today() - timedelta(days=2)   # archive API needs a small lag from "today"
START_DATE = END_DATE - timedelta(days=365)

OUTPUT_CSV = DATA / "badulla_rainfall_1year.csv"

BASE_URL = "https://archive-api.open-meteo.com/v1/archive"


def fetch_rainfall_data():
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": START_DATE.isoformat(),
        "end_date": END_DATE.isoformat(),
        "daily": [
            "precipitation_sum",
            "temperature_2m_max",
            "temperature_2m_min",
            "relative_humidity_2m_mean",
        ],
        "timezone": "Asia/Colombo",
    }

    print(f"Fetching data for Badulla ({LATITUDE}, {LONGITUDE})")
    print(f"Date range: {START_DATE} to {END_DATE}")

    response = requests.get(BASE_URL, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()

    daily = data["daily"]
    df = pd.DataFrame({
        "date": daily["time"],
        "rainfall_mm": daily["precipitation_sum"],
        "temperature_max_c": daily["temperature_2m_max"],
        "temperature_min_c": daily["temperature_2m_min"],
        "humidity_mean_pct": daily["relative_humidity_2m_mean"],
    })

    df["date"] = pd.to_datetime(df["date"])
    return df


def main():
    df = fetch_rainfall_data()

    df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nSaved {len(df)} days of data to {OUTPUT_CSV}")

    print("\n--- Quick summary ---")
    print(f"Total rainfall over the year: {df['rainfall_mm'].sum():.1f} mm")
    print(f"Wettest day: {df.loc[df['rainfall_mm'].idxmax(), 'date'].date()} "
          f"({df['rainfall_mm'].max():.1f} mm)")
    print(f"Average daily rainfall: {df['rainfall_mm'].mean():.2f} mm")
    print(f"Days with rain (>1mm): {(df['rainfall_mm'] > 1).sum()} / {len(df)}")

    print("\n--- First 5 rows ---")
    print(df.head())


if __name__ == "__main__":
    main()