"""Shared setup for the hourly rainfall data used by the analytics scripts.

Rainfall comes from Open-Meteo, in two ways:
  * archive API   - historical reanalysis, about 5 days behind real time
  * forecast API  - recent hours (past_days), used for the live path

Both write into one store, data/real_rainfall_data.csv, with one row per hour.

Timestamp convention
--------------------
Open-Meteo hourly precipitation is the sum of the PRECEDING hour. The row
stamped 10:00 UTC covers 09:00-10:00 and is complete (usable) at 10:00.
"""
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent

STORE_FILE = BASE_DIR / "data" / "real_rainfall_data.csv"

# Approximate Badulla town coordinates.
# Replace these with the plantation's exact coordinates when available.
LATITUDE = 6.99
LONGITUDE = 81.05
LOCATION_LABEL = "Badulla plantation area - approximate coordinates"

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

SOURCE_ARCHIVE = "OPEN_METEO_HISTORICAL_REANALYSIS"
SOURCE_RECENT = "OPEN_METEO_FORECAST_API_RECENT"

# When both sources have an hour, the archive value wins.
SOURCE_PRIORITY = {SOURCE_RECENT: 0, SOURCE_ARCHIVE: 1}

ARCHIVE_DELAY_DAYS = 5
MAX_PAST_DAYS = 92

# "precipitation" is the total (rain + showers + snow). Use it for features:
# "rain" alone excludes convective showers, which matter in Sri Lanka.
RAIN_COLUMN = "precipitation_mm"

# Weather is reported unavailable if the newest hour is older than this.
MAX_STALE_HOURS = 3

STORE_COLUMNS = [
    "timestamp",
    "rain_mm",
    "precipitation_mm",
    "location",
    "latitude_requested",
    "longitude_requested",
    "data_source",
    "fetched_at",
]


def _request_hourly(url, params):
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()

    hourly = payload.get("hourly")
    if not hourly or not hourly.get("time"):
        raise ValueError(f"Hourly weather data missing from API response: {payload}")

    return payload, hourly


def _hourly_to_frame(hourly, source):
    return pd.DataFrame({
        "timestamp": pd.to_datetime(hourly["time"], utc=True),
        "rain_mm": pd.to_numeric(
            pd.Series(hourly["rain"]), errors="coerce"
        ).to_numpy(),
        "precipitation_mm": pd.to_numeric(
            pd.Series(hourly["precipitation"]), errors="coerce"
        ).to_numpy(),
        "data_source": source,
    })


def fetch_archive(start_date, end_date):
    """Historical hourly rainfall for start_date..end_date (YYYY-MM-DD, UTC)."""
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "rain,precipitation",
        "timezone": "UTC",
        "precipitation_unit": "mm",
    }
    payload, hourly = _request_hourly(ARCHIVE_URL, params)
    return payload, _hourly_to_frame(hourly, SOURCE_ARCHIVE)


def fetch_recent(past_days=3):
    """Hourly rainfall for the last past_days days, up to the latest completed hour."""
    if not 1 <= past_days <= MAX_PAST_DAYS:
        raise ValueError(f"past_days must be between 1 and {MAX_PAST_DAYS}.")

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "hourly": "rain,precipitation",
        "past_days": past_days,
        "forecast_days": 1,
        "timezone": "UTC",
        "precipitation_unit": "mm",
    }
    payload, hourly = _request_hourly(FORECAST_URL, params)
    frame = _hourly_to_frame(hourly, SOURCE_RECENT)

    # The response also contains future hours, which are forecasts. A row is
    # only a completed observation once its timestamp has passed.
    now = pd.Timestamp.now(tz="UTC")
    return payload, frame[frame["timestamp"] <= now].reset_index(drop=True)


def load_store():
    """Read the rainfall store with UTC timestamps."""
    if not STORE_FILE.exists():
        raise FileNotFoundError(STORE_FILE)

    df = pd.read_csv(STORE_FILE)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)

    if "fetched_at" in df.columns:
        df["fetched_at"] = pd.to_datetime(df["fetched_at"], utc=True, errors="coerce")
    else:
        df["fetched_at"] = pd.NaT

    return df.sort_values("timestamp").reset_index(drop=True)


def save_to_store(new):
    """Merge freshly fetched hours into the store, one row per timestamp.

    For a timestamp present in both, a row with a value beats an empty one,
    then the archive beats the recent feed, then the newer fetch wins.
    """
    new = new.copy()
    new["location"] = LOCATION_LABEL
    new["latitude_requested"] = LATITUDE
    new["longitude_requested"] = LONGITUDE
    new["fetched_at"] = pd.Timestamp.now(tz="UTC")

    if STORE_FILE.exists():
        combined = pd.concat([load_store(), new], ignore_index=True)
    else:
        combined = new

    combined["_has_value"] = combined[RAIN_COLUMN].notna()
    combined["_priority"] = combined["data_source"].map(SOURCE_PRIORITY).fillna(-1)

    combined = (
        combined.sort_values(["timestamp", "_has_value", "_priority", "fetched_at"])
        .drop_duplicates("timestamp", keep="last")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )

    combined = combined[STORE_COLUMNS]
    STORE_FILE.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(STORE_FILE, index=False)
    return combined


def complete_hourly(store):
    """Reindex to an unbroken hourly grid so missing hours become NaN rows.

    Rolling windows over this grid never silently span a gap.
    """
    s = store.drop_duplicates("timestamp").set_index("timestamp").sort_index()
    grid = pd.date_range(s.index.min(), s.index.max(), freq="1h")
    out = s.reindex(grid)
    out.index.name = "timestamp"
    return out.reset_index()


def weather_status(store=None, now=None):
    """Weather data availability status (Output 9).

    Available means the newest hour with a value is at most MAX_STALE_HOURS old.
    """
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)

    try:
        store = load_store() if store is None else store
    except FileNotFoundError:
        return {
            "available": False,
            "latest_timestamp": None,
            "age_hours": None,
            "reason": "rainfall store does not exist",
        }

    valid = store.loc[
        store[RAIN_COLUMN].notna() & (store["timestamp"] <= now), "timestamp"
    ]
    if valid.empty:
        return {
            "available": False,
            "latest_timestamp": None,
            "age_hours": None,
            "reason": "no rainfall values in the store",
        }

    latest = valid.max()
    age_hours = (now - latest) / pd.Timedelta(hours=1)
    available = bool(age_hours <= MAX_STALE_HOURS)

    return {
        "available": available,
        "latest_timestamp": latest,
        "age_hours": round(float(age_hours), 2),
        "reason": "ok" if available else f"newest rainfall hour is older than {MAX_STALE_HOURS}h",
    }
