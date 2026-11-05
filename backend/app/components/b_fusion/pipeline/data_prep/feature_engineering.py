"""
feature_engineering.py

Step: Feature Engineering (Component B, CadenceGuard)

Takes the fused dataset (fused_dataset.csv) and builds:
  1. Rolling statistics (mean, std) for key sensors
  2. Lag features (past values of rainfall/water sensors)
  3. Water Aggression Index (WAI) - z-score based, handles uncalibrated sensors gracefully
  4. Pump Stress Index (PSI) - z-score based, from vibration/temperature/current
  5. Availability flags: psi_available, wai_available, calibrated_inputs, placeholder_pump_id

Output: featured_dataset.csv
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

import numpy as np
import pandas as pd

INPUT_CSV = DATA / "fused_dataset.csv"
OUTPUT_CSV = DATA / "featured_dataset.csv"

# Rolling window sizes (in number of 5-minute rows)
# 1 hour = 12 rows, 6 hours = 72 rows
ROLLING_WINDOWS = {"1h": 12, "6h": 72}

# Lag steps (in number of 5-minute rows) - e.g. 1 day ago = 288 rows
LAG_STEPS = {"1d": 288}


def add_rolling_features(df, columns):
    for col in columns:
        if col in df.columns:
            for label, window in ROLLING_WINDOWS.items():
                df[f"{col}_roll_mean_{label}"] = df[col].rolling(window, min_periods=1).mean()
                df[f"{col}_roll_std_{label}"] = df[col].rolling(window, min_periods=1).std()
    return df


def add_lag_features(df, columns):
    for col in columns:
        if col in df.columns:
            for label, steps in LAG_STEPS.items():
                df[f"{col}_lag_{label}"] = df[col].shift(steps)
    return df


def zscore(series):
    s = series.std()
    if s == 0 or pd.isna(s):
        return pd.Series(0.0, index=series.index)
    return (series - series.mean()) / s


def add_water_aggression_index(df):
    """
    WAI: z-score based combination of pH deviation from neutral (7.0),
    turbidity, and conductivity (or TDS if available).
    If sensors are uncalibrated (all NaN), WAI is set to NaN.
    """
    components = []
    if "pH" in df.columns and df["pH"].notna().any():
        ph_dev = (df["pH"] - 7.0).abs()
        components.append(zscore(ph_dev))

    if "turbidity" in df.columns and df["turbidity"].notna().any():
        components.append(zscore(df["turbidity"]))

    if "conductivity" in df.columns and df["conductivity"].notna().any():
        components.append(zscore(df["conductivity"]))
    elif "tds" in df.columns and df["tds"].notna().any():
        components.append(zscore(df["tds"]))

    df["wai_components_used"] = float(len(components))
    df["wai_available"] = len(components) >= 2

    if len(components) >= 2:
        df["water_aggression_index"] = sum(components) / len(components)
    else:
        df["water_aggression_index"] = np.nan

    return df


def add_pump_stress_index(df):
    """
    PSI: z-score based combination of vibration, temperature, and current.
    Higher PSI = more mechanical stress on the pump.
    """
    needed = ["vibration", "temperature", "current"]
    has_inputs = all(col in df.columns and df[col].notna().any() for col in needed)
    df["psi_available"] = has_inputs

    if has_inputs:
        v_z = zscore(df["vibration"])
        t_z = zscore(df["temperature"])
        c_z = zscore(df["current"])
        df["pump_stress_index"] = (v_z + t_z + c_z) / 3.0
    else:
        df["pump_stress_index"] = np.nan

    return df


def add_metadata_flags(df):
    pump_id = df["pump_id"].iloc[0] if "pump_id" in df.columns else "test"
    df["placeholder_pump_id"] = bool(pump_id == "test")
    df["weather_available"] = bool("rainfall_mm" in df.columns and df["rainfall_mm"].notna().any())

    calibrated = False
    if "pH" in df.columns and df["pH"].notna().any() and "turbidity" in df.columns and df["turbidity"].notna().any():
        calibrated = True
    df["calibrated_inputs"] = calibrated

    return df


def main():
    df = pd.read_csv(INPUT_CSV, index_col=0, parse_dates=True)
    print(f"Loaded fused dataset: {df.shape}")

    # --- Rolling stats for key mechanical + water sensors ---
    rolling_cols = ["vibration", "temperature", "current", "pH", "turbidity", "conductivity", "tds"]
    df = add_rolling_features(df, rolling_cols)

    # --- Lag features for rainfall and water sensors ---
    lag_cols = ["rainfall_mm", "pH", "turbidity"]
    df = add_lag_features(df, lag_cols)

    # --- Custom indices & flags ---
    df = add_water_aggression_index(df)
    df = add_pump_stress_index(df)
    df = add_metadata_flags(df)

    df.to_csv(OUTPUT_CSV)
    print(f"\nSaved featured dataset: {OUTPUT_CSV}")
    print(f"Shape: {df.shape}")
    print(f"Columns: {len(df.columns)}")

    print("\n--- Preview of index and flag columns ---")
    numeric_preview = [c for c in ["water_aggression_index", "pump_stress_index"] if c in df.columns]
    print(df[numeric_preview].describe().round(4))
    print("\n--- Availability Flags ---")
    flag_preview = [c for c in ["psi_available", "wai_available", "calibrated_inputs", "placeholder_pump_id"] if c in df.columns]
    for flag in flag_preview:
        print(f"  {flag:<22}: {df[flag].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
