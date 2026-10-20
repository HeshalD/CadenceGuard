"""
fuse_datasets.py (v2 - with preprocessing)

Step: Data Preprocessing + Synchronization & Normalization (Component B, CadenceGuard)

Loads the three separate datasets:
  - badulla_rainfall_1year.csv   (real, daily)
  - synthetic_mechanical.csv     (synthetic, every 10s)
  - synthetic_waterquality.csv   (synthetic, every 5min, rainfall-conditioned)

PREPROCESSING (new in v2):
  - Removes duplicate timestamps
  - Flags/reports missing values per column
  - Flags out-of-range values for known physical limits (e.g. pH 0-14)
    and replaces them with NaN so they don't corrupt downstream stats

Then resamples all three onto a common time resolution and merges them
into one aligned DataFrame.

Output: fused_dataset.csv
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from paths import DATA

import pandas as pd

# ---- Config ----
COMMON_FREQ = "5min"

RAINFALL_CSV = DATA / "badulla_rainfall_1year.csv"
MECHANICAL_CSV = DATA / "synthetic_mechanical.csv"
WATERQUALITY_CSV = DATA / "synthetic_waterquality.csv"
OUTPUT_CSV = DATA / "fused_dataset.csv"

# Known physically valid ranges per sensor -- values outside these are
# treated as sensor errors/outliers and replaced with NaN.
VALID_RANGES = {
    "pH": (0, 14),
    "turbidity": (0, None),        # can't be negative; no fixed upper bound
    "conductivity": (0, None),     # can't be negative
    "vibration": (0, None),        # can't be negative
    "temperature": (-10, 150),     # generous range for a pump's operating temp
    "current": (0, None),          # can't be negative
    "rainfall_mm": (0, None),      # can't be negative
}


def load_raw(path, timestamp_col):
    df = pd.read_csv(path)
    df[timestamp_col] = pd.to_datetime(df[timestamp_col])
    df = df.set_index(timestamp_col).sort_index()
    return df


def preprocess(df, name):
    """Clean one dataset: remove duplicate timestamps, flag missing
    values, and null out physically impossible readings."""
    initial_rows = len(df)

    # --- Remove duplicate timestamps (keep first occurrence) ---
    duplicates = df.index.duplicated(keep="first")
    n_duplicates = duplicates.sum()
    if n_duplicates > 0:
        df = df[~duplicates]

    # --- Flag out-of-range values per column, set to NaN ---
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
                df.loc[mask, col] = pd.NA
            outlier_counts[col] = n_outliers

    # --- Report missing values (including newly-nulled outliers) ---
    missing_counts = df.isna().sum()

    print(f"\n--- Preprocessing report: {name} ---")
    print(f"Rows: {initial_rows} -> {len(df)} (removed {n_duplicates} duplicate timestamps)")
    if outlier_counts:
        print(f"Out-of-range values nulled per column: {outlier_counts}")
    print(f"Missing values per column (after cleaning):\n{missing_counts[missing_counts > 0]}")

    return df


def main():
    # --- Load ---
    rainfall = load_raw(RAINFALL_CSV, "date")
    mechanical = load_raw(MECHANICAL_CSV, "timestamp")
    water = load_raw(WATERQUALITY_CSV, "timestamp")

    # --- Preprocess each dataset ---
    rainfall = preprocess(rainfall, "Rainfall")
    mechanical = preprocess(mechanical, "Mechanical")
    water = preprocess(water, "Water quality")

    print(f"\nRainfall range: {rainfall.index.min()} to {rainfall.index.max()}")
    print(f"Mechanical range: {mechanical.index.min()} to {mechanical.index.max()}")
    print(f"Water quality range: {water.index.min()} to {water.index.max()}")

    # --- Resample each to common frequency ---
    mechanical_numeric = mechanical.select_dtypes(include="number")
    mechanical_resampled = mechanical_numeric.resample(COMMON_FREQ).mean()

    water_numeric = water.select_dtypes(include="number")
    water_resampled = water_numeric.resample(COMMON_FREQ).mean()

    rainfall_numeric = rainfall.select_dtypes(include="number")
    rainfall_resampled = rainfall_numeric.resample(COMMON_FREQ).ffill()

    # --- Merge onto a shared time index ---
    fused = mechanical_resampled.join(water_resampled, how="outer", rsuffix="_water")
    fused = fused.join(rainfall_resampled, how="outer", rsuffix="_rain")

    fused = fused.dropna(how="all")

    # Fill any remaining small gaps left by nulled outliers (forward-fill,
    # since sensor readings don't change drastically between the 5-min
    # steps around a single bad reading)
    fused = fused.ffill()

    fused.to_csv(OUTPUT_CSV)
    print(f"\nSaved fused dataset: {OUTPUT_CSV}")
    print(f"Shape: {fused.shape}")
    print("\n--- Preview ---")
    print(fused.head())
    print("\n--- Missing values per column (final) ---")
    print(fused.isna().sum())


if __name__ == "__main__":
    main()