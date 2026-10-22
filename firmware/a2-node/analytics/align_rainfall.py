
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent

SENSOR_FILE = BASE_DIR / "data" / "cleaned_sensor_data.csv"
RAINFALL_FILE = BASE_DIR / "data" / "real_rainfall_data.csv"
OUTPUT_FILE = BASE_DIR / "data" / "sensor_weather_aligned.csv"


def main():
    if not SENSOR_FILE.exists():
        raise FileNotFoundError(SENSOR_FILE)

    if not RAINFALL_FILE.exists():
        raise FileNotFoundError(RAINFALL_FILE)

    sensors = pd.read_csv(
        SENSOR_FILE,
        parse_dates=["timestamp"],
    )

    weather = pd.read_csv(
        RAINFALL_FILE,
        parse_dates=["timestamp"],
    )

    sensors["timestamp"] = pd.to_datetime(
        sensors["timestamp"], utc=True
    )
    weather["timestamp"] = pd.to_datetime(
        weather["timestamp"], utc=True
    )

    sensors = sensors.sort_values("timestamp").copy()
    weather = weather.sort_values("timestamp").copy()

    if sensors["timestamp"].isna().any():
        raise ValueError("Sensor data contains invalid timestamps.")

    if weather["timestamp"].isna().any():
        raise ValueError("Weather data contains invalid timestamps.")

    if sensors["timestamp"].duplicated().any():
        raise ValueError("Duplicate sensor timestamps found.")

    if weather["timestamp"].duplicated().any():
        raise ValueError("Duplicate weather timestamps found.")

    # Open-Meteo hourly rainfall is the sum of the PRECEDING hour, so the
    # row stamped 10:00 covers 09:00-10:00 and is complete at 10:00.
    weather["available_at"] = weather["timestamp"]

    weather_for_merge = weather[
        [
            "available_at",
            "rain_mm",
            "precipitation_mm",
        ]
    ].rename(
        columns={
            "rain_mm": "previous_completed_hour_rain_mm",
            "precipitation_mm":
                "previous_completed_hour_precipitation_mm",
        }
    )

    # Match each sensor record with the latest completed weather hour.
    aligned = pd.merge_asof(
        sensors.sort_values("timestamp"),
        weather_for_merge.sort_values("available_at"),
        left_on="timestamp",
        right_on="available_at",
        direction="backward",
        # Only the latest completed hour is acceptable. If that hour is
        # missing, the record stays unmatched instead of using older rain.
        tolerance=pd.Timedelta(hours=1),
    )

    aligned["weather_age_minutes"] = (
        (aligned["timestamp"] - aligned["available_at"])
        / pd.Timedelta(minutes=1)
    )

    aligned["weather_match"] = (
        aligned["previous_completed_hour_rain_mm"].notna()
    )

    aligned["weather_data_source"] = (
        "OPEN_METEO_HISTORICAL_REANALYSIS"
    )

    aligned.to_csv(OUTPUT_FILE, index=False)

    print("Sensor-weather alignment completed.")
    print(f"Sensor records: {len(sensors)}")
    print(f"Aligned records: {len(aligned)}")
    print(
        "Records with matched weather:",
        int(aligned["weather_match"].sum()),
    )
    print(
        "Records without matched weather:",
        int((~aligned["weather_match"]).sum()),
    )
    print(f"Output: {OUTPUT_FILE}")

    print("\nFirst five aligned records:")
    print(
        aligned[
            [
                "timestamp",
                "turbidity_ntu",
                "previous_completed_hour_rain_mm",
                "weather_match",
            ]
        ].head().to_string(index=False)
    )

    print(
        "\nIMPORTANT: This uses synthetic sensor measurements and "
        "historical weather estimates. It does not establish a "
        "real rainfall-water-quality relationship."
    )


if __name__ == "__main__":
    main()
