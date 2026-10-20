"""
feature_engineering.py

Step: Feature Engineering (Component B, CadenceGuard)

Takes the fused dataset (fused_dataset.csv) and builds:
  1. Rolling statistics (mean, std) for key sensors
  2. Lag features (past values of rainfall/water sensors)
  3. Water Aggression Index (WAI) - z-score based, from pH/turbidity/conductivity
  4. Pump Stress Index (PSI) - z-score based, from vibration/temperature/current

Output: featured_dataset.csv
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from paths import DATA

import pandas as pd
import numpy as np

INPUT_CSV = DATA / "fused_dataset.csv"
OUTPUT_CSV = DATA / "featured_dataset.csv"

# Rolling window sizes (in number of 5-minute rows)
# 1 hour = 12 rows, 6 hours = 72 rows
ROLLING_WINDOWS = {"1h": 12, "6h": 72}

# Lag steps (in number of 5-minute rows) - e.g. 1 day ago = 288 rows
LAG_STEPS = {"1d": 288}


def add_rolling_features(df, columns):
    for col in columns:
        for label, window in ROLLING_WINDOWS.items():
            df[f"{col}_roll_mean_{label}"] = df[col].rolling(window, min_periods=1).mean()
            df[f"{col}_roll_std_{label}"] = df[col].rolling(window, min_periods=1).std()
    return df


def add_lag_features(df, columns):
    for col in columns:
        for label, steps in LAG_STEPS.items():
            df[f"{col}_lag_{label}"] = df[col].shift(steps)
    return df


def zscore(series):
    return (series - series.mean()) / series.std()


def add_water_aggression_index(df):
    """
    WAI: z-score based combination of pH deviation from neutral (7.0),
    turbidity, and conductivity. Higher WAI = more chemically aggressive
    water conditions (more corrosive/scaling/abrasive potential).
    """
    ph_deviation = (df["pH"] - 7.0).abs()  # distance from neutral, either direction is bad
    ph_z = zscore(ph_deviation)
    turbidity_z = zscore(df["turbidity"])
    conductivity_z = zscore(df["conductivity"])

    df["water_aggression_index"] = (ph_z + turbidity_z + conductivity_z) / 3
    return df


def add_pump_stress_index(df):
    """
    PSI: z-score based combination of vibration, temperature, and current.
    Higher PSI = more mechanical stress on the pump.
    """
    vibration_z = zscore(df["vibration"])
    temperature_z = zscore(df["temperature"])
    current_z = zscore(df["current"])

    df["pump_stress_index"] = (vibration_z + temperature_z + current_z) / 3
    return df


def main():
    df = pd.read_csv(INPUT_CSV, index_col="timestamp", parse_dates=True)
    print(f"Loaded fused dataset: {df.shape}")

    # --- Rolling stats for key mechanical + water sensors ---
    rolling_cols = ["vibration", "temperature", "current", "pH", "turbidity", "conductivity"]
    df = add_rolling_features(df, rolling_cols)

    # --- Lag features for rainfall and water sensors ---
    lag_cols = ["rainfall_mm", "pH", "turbidity"]
    df = add_lag_features(df, lag_cols)

    # --- Custom indices ---
    df = add_water_aggression_index(df)
    df = add_pump_stress_index(df)

    df.to_csv(OUTPUT_CSV)
    print(f"\nSaved featured dataset: {OUTPUT_CSV}")
    print(f"Shape: {df.shape}")
    print(f"Columns: {list(df.columns)}")

    print("\n--- Preview of new index columns ---")
    print(df[["water_aggression_index", "pump_stress_index"]].describe())


if __name__ == "__main__":
    main()