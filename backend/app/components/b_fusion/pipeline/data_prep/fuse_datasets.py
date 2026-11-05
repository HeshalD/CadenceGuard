"""
fuse_datasets.py (v3 - supports both legacy and 54-field A1 / 20-field A2 schema)

Step: Data Preprocessing + Synchronization & Normalization (Component B, CadenceGuard)

Loads the three separate datasets:
  - badulla_rainfall_1year.csv   (real, daily)
  - mechanical CSV               (54-field synthetic_mech_v4 or legacy synthetic_mechanical)
  - water-quality CSV            (20-field synthetic_water_v4 or legacy synthetic_waterquality)

Preprocesses, maps fields, resamples onto a common 5-minute time resolution, and merges
them into one aligned DataFrame.

Output: fused_dataset.csv
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

import numpy as np
import pandas as pd

# ---- Config ----
COMMON_FREQ = "5min"

RAINFALL_CSV = DATA / "badulla_rainfall_1year.csv"
OUTPUT_CSV = DATA / "fused_dataset.csv"

# Known physically valid ranges per sensor
VALID_RANGES = {
    "pH": (0, 14),
    "turbidity": (0, None),
    "conductivity": (0, None),
    "vibration": (0, None),
    "temperature": (-10, 150),
    "temp_c": (-10, 150),
    "current": (0, None),
    "current_rms_raw": (0, None),
    "rainfall_mm": (0, None),
}


def find_input_files():
    """Finds either the new v4 schema or legacy synthetic files."""
    mech_v4 = DATA / "live" / "synthetic_mech_v4.csv"
    mech_legacy = DATA / "synthetic_mechanical.csv"
    mech_path = mech_v4 if mech_v4.exists() else mech_legacy

    water_v4 = DATA / "live" / "synthetic_water_v4.csv"
    water_legacy = DATA / "synthetic_waterquality.csv"
    water_path = water_v4 if water_v4.exists() else water_legacy

    return mech_path, water_path


def load_raw(path, timestamp_col):
    df = pd.read_csv(path)
    df[timestamp_col] = pd.to_datetime(df[timestamp_col], utc=True)
    df = df.set_index(timestamp_col).sort_index()
    return df


def preprocess(df, name):
    """Clean one dataset: remove duplicate timestamps, flag missing
    values, and null out physically impossible readings."""
    initial_rows = len(df)

    duplicates = df.index.duplicated(keep="first")
    n_duplicates = duplicates.sum()
    if n_duplicates > 0:
        df = df[~duplicates]

    outlier_counts = {}
    for col, (low, high) in VALID_RANGES.items():
        if col in df.columns:
            mask = pd.Series(False, index=df.index)
            if low is not None:
                mask |= df[col] < low
            if high is not None:
                mask |= df[col] > high
            n_outliers = mask.sum()
            if n_outliers > 0:
                df.loc[mask, col] = np.nan
            outlier_counts[col] = n_outliers

    missing_counts = df.isna().sum()

    print(f"\n--- Preprocessing report: {name} ---")
    print(f"Rows: {initial_rows} -> {len(df)} (removed {n_duplicates} duplicate timestamps)")
    if outlier_counts and any(v > 0 for v in outlier_counts.values()):
        print(f"Out-of-range values nulled per column: {outlier_counts}")
    cols_with_missing = missing_counts[missing_counts > 0]
    if not cols_with_missing.empty:
        print(f"Missing values per column ({len(cols_with_missing)} columns have NaNs)")

    return df


def main():
    mech_path, water_path = find_input_files()
    print(f"Loading mechanical: {mech_path}")
    print(f"Loading water:      {water_path}")
    print(f"Loading rainfall:   {RAINFALL_CSV}")

    rainfall = load_raw(RAINFALL_CSV, "date")
    mechanical = load_raw(mech_path, "timestamp")
    water = load_raw(water_path, "timestamp")

    # Clean
    rainfall = preprocess(rainfall, "Rainfall")
    mechanical = preprocess(mechanical, "Mechanical")
    water = preprocess(water, "Water quality")

    # Resample mechanical
    mech_numeric = mechanical.select_dtypes(include="number").resample(COMMON_FREQ).mean()

    # Check if mechanical is new 54-field A1 schema
    if "accel_x_std" in mech_numeric.columns and "accel_y_std" in mech_numeric.columns and "accel_z_std" in mech_numeric.columns:
        print("\nDetected A1 54-field schema: deriving vibration and mapping temperature/current...")
        mech_numeric["vibration"] = np.sqrt(
            mech_numeric["accel_x_std"] ** 2 +
            mech_numeric["accel_y_std"] ** 2 +
            mech_numeric["accel_z_std"] ** 2
        )
        if "temp_c" in mech_numeric.columns and "temperature" not in mech_numeric.columns:
            mech_numeric["temperature"] = mech_numeric["temp_c"]
        if "current_rms_raw" in mech_numeric.columns and "current" not in mech_numeric.columns:
            mech_numeric["current"] = mech_numeric["current_rms_raw"]

    # Resample water
    water_numeric = water.select_dtypes(include="number").resample(COMMON_FREQ).mean()
    water_bool = water.select_dtypes(include="bool").resample(COMMON_FREQ).min()

    # Map water fields if A2 schema
    if "ph_raw" in water_numeric.columns or "turbidity_raw" in water_numeric.columns:
        print("Detected A2 water schema: mapping pH/turbidity/tds (NaN if uncalibrated)...")
        if "ph" in water_numeric.columns:
            water_numeric["pH"] = water_numeric["ph"]
        elif "pH" not in water_numeric.columns:
            water_numeric["pH"] = np.nan

        if "turbidity_ntu" in water_numeric.columns:
            water_numeric["turbidity"] = water_numeric["turbidity_ntu"]
        elif "turbidity" not in water_numeric.columns:
            water_numeric["turbidity"] = np.nan

        if "tds_ppm" in water_numeric.columns:
            water_numeric["tds"] = water_numeric["tds_ppm"]
        elif "tds" not in water_numeric.columns:
            water_numeric["tds"] = np.nan

        if "conductivity" in water_numeric.columns:
            pass
        elif "tds_ppm" in water_numeric.columns:
            # Electrical conductivity derived from TDS (uS/cm ≈ TDS / 0.65)
            water_numeric["conductivity"] = water_numeric["tds_ppm"] / 0.65
        elif "conductivity" not in water_numeric.columns:
            water_numeric["conductivity"] = np.nan

    # Resample rainfall
    rainfall_numeric = rainfall.select_dtypes(include="number").resample(COMMON_FREQ).ffill()

    # Merge
    fused = mech_numeric.join(water_numeric, how="outer", rsuffix="_water")
    if not water_bool.empty:
        fused = fused.join(water_bool, how="outer")
    fused = fused.join(rainfall_numeric, how="outer", rsuffix="_rain")
    fused = fused.dropna(how="all")

    # Forward fill remaining small sensor gaps so synthetic data has continuous valid rows
    fused = fused.ffill().bfill()

    # Carry tags if available
    for tag in ["site", "pump_id", "node", "type", "topic"]:
        if tag in mechanical.columns:
            fused[tag] = mechanical[tag].iloc[0]

    fused.index.name = "timestamp"
    fused.to_csv(OUTPUT_CSV)
    print(f"\nSaved fused dataset: {OUTPUT_CSV}")
    print(f"Shape: {fused.shape}")
    print("\n--- Preview ---")
    preview_cols = [c for c in ["vibration", "temperature", "current", "pH", "turbidity", "tds", "conductivity", "rainfall_mm"] if c in fused.columns]
    print(fused[preview_cols].head())


if __name__ == "__main__":
    main()
