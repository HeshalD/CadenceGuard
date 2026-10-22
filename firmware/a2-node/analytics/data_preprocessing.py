
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "synthetic_sensor_data.csv"
OUTPUT_FILE = BASE_DIR / "data" / "cleaned_sensor_data.csv"

REQUIRED_COLUMNS = [
    "timestamp",
    "ph",
    "turbidity_ntu",
    "tds_ppm",
    "flow_lpm",
    "rainfall_mm",
]

def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input dataset not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    missing_columns = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    original_count = len(df)

    # Parse timestamps and sort chronologically.
    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        utc=True,
        errors="coerce",
    )

    # Convert sensor measurements to numeric values.
    numeric_columns = [
        "ph",
        "turbidity_ntu",
        "tds_ppm",
        "flow_lpm",
        "rainfall_mm",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce",
        )

    # Identify missing timestamps and measurements.
    df["timestamp_valid"] = df["timestamp"].notna()

    # Flow is optional until its calibration is confirmed. A missing flow
    # value means "unavailable", not zero, and it must not make the whole
    # record invalid for pH, turbidity and TDS.
    df["water_measurements_present"] = (
        df[["ph", "turbidity_ntu", "tds_ppm"]]
        .notna()
        .all(axis=1)
    )

    df["flow_available"] = df["flow_lpm"].notna() & (df["flow_lpm"] >= 0)

    # Flag physically impossible or suspicious values.
    # These are preliminary checks, not calibration rules.
    df["basic_range_valid"] = (
        df["ph"].between(0, 14)
        & (df["turbidity_ntu"] >= 0)
        & (df["tds_ppm"] >= 0)
        & (df["flow_lpm"].isna() | (df["flow_lpm"] >= 0))
        & (df["rainfall_mm"].isna() | (df["rainfall_mm"] >= 0))
    )

    # Keep rows for inspection, but mark unusable records.
    df["record_valid"] = (
        df["timestamp_valid"]
        & df["water_measurements_present"]
        & df["basic_range_valid"]
    )

    # Sort chronologically; remove duplicate timestamps.
    df = df.sort_values("timestamp")
    duplicate_timestamps = int(
        df["timestamp"].duplicated(keep="first").sum()
    )

    df = df.drop_duplicates(
        subset=["timestamp"],
        keep="first",
    )

    # Do not silently fill missing sensor readings.
    df.to_csv(OUTPUT_FILE, index=False)

    print("Data preprocessing completed.")
    print(f"Input rows: {original_count}")
    print(f"Output rows: {len(df)}")
    print(f"Duplicate timestamps removed: {duplicate_timestamps}")
    print(f"Invalid records flagged: {(~df['record_valid']).sum()}")
    print(f"Output file: {OUTPUT_FILE}")

    print("\nValidation summary:")
    print(df["record_valid"].value_counts(dropna=False))

    print("\nFirst five records:")
    print(df.head().to_string(index=False))


if __name__ == "__main__":
    main()
