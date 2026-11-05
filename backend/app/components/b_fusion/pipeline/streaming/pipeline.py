"""
pipeline.py

Reusable processing functions for Component B. Works on CSV batches or streaming
live data from InfluxDB.

Supports both:
  - New A1 (54-field mech) / A2 (20-field water) schema -> 133 total features
  - Legacy 3-sensor schema -> 39 features

Key functions:
  preprocess(df)                    remove duplicate timestamps, null impossible values
  fuse(mech, water, rain, a, b)     resample to common 5-min grid, map signals, and merge
  add_features(fused, baseline)     rolling stats, lag features, flags, WAI, PSI
  process_window(...)               all of the above for one time window
"""

try:
    from paths import DATA
except ImportError:
    from streaming.paths import DATA

import json
import numpy as np
import pandas as pd

COMMON_FREQ = "5min"
BIN = pd.Timedelta(COMMON_FREQ)

ROLLING_WINDOWS = {"1h": 12, "6h": 72}   # in 5-min rows
LAG_STEPS = {"1d": 288}                  # in 5-min rows
LOOKBACK = pd.Timedelta(hours=25)        # history needed: 1-day lag + 1h margin

VALID_RANGES = {
    "pH": (0, 14),
    "ph": (0, 14),
    "turbidity": (0, None),
    "turbidity_ntu": (0, None),
    "conductivity": (0, None),
    "vibration": (0, None),
    "temperature": (-10, 150),
    "temp_c": (-10, 150),
    "current": (0, None),
    "current_rms_raw": (0, None),
    "rainfall_mm": (0, None),
}

CORE_SIGNALS = ["vibration", "temperature", "current", "pH", "turbidity", "conductivity", "tds"]
# live_v2 rolls exactly these (24 fields, see output_schema.json); tds is not rolled there
ROLLING_COLUMNS = ["vibration", "temperature", "current", "pH", "turbidity", "conductivity"]
LAG_COLUMNS = ["rainfall_mm", "pH", "turbidity"]


def load_baseline(path=None):
    path = path or DATA / "baseline_stats.json"
    with open(path) as f:
        return json.load(f)["stats"]


def preprocess(df):
    """Drop duplicate timestamps, sort, and null out physically impossible values."""
    if df.empty:
        return df
    df = df[~df.index.duplicated(keep="first")].sort_index().copy()
    for col, (low, high) in VALID_RANGES.items():
        if col in df.columns:
            bad = pd.Series(False, index=df.index)
            if low is not None:
                bad |= df[col] < low
            if high is not None:
                bad |= df[col] > high
            df.loc[bad, col] = np.nan
    return df


def fuse(mech, water, rain, start, end):
    """Merge the three sources onto one 5-min grid from `start` to `end` (inclusive)."""
    idx = pd.date_range(start, end, freq=COMMON_FREQ)

    mech_r = mech.select_dtypes("number").resample(COMMON_FREQ).mean().reindex(idx)
    water_r = water.select_dtypes("number").resample(COMMON_FREQ).mean().reindex(idx)

    # Check if mechanical has A1 54-field schema (derive vibration, temp, current)
    if "accel_x_std" in mech_r.columns and "accel_y_std" in mech_r.columns and "accel_z_std" in mech_r.columns:
        mech_r["vibration"] = np.sqrt(
            mech_r["accel_x_std"] ** 2 +
            mech_r["accel_y_std"] ** 2 +
            mech_r["accel_z_std"] ** 2
        )
        if "temp_c" in mech_r.columns and "temperature" not in mech_r.columns:
            mech_r["temperature"] = mech_r["temp_c"]
        if "current_rms_raw" in mech_r.columns and "current" not in mech_r.columns:
            mech_r["current"] = mech_r["current_rms_raw"]

    # Check if water has A2 schema (map pH, turbidity, tds, conductivity)
    if "ph_raw" in water_r.columns or "turbidity_raw" in water_r.columns:
        if "ph" in water_r.columns:
            water_r["pH"] = water_r["ph"]
        elif "pH" not in water_r.columns:
            water_r["pH"] = np.nan

        if "turbidity_ntu" in water_r.columns:
            water_r["turbidity"] = water_r["turbidity_ntu"]
        elif "turbidity" not in water_r.columns:
            water_r["turbidity"] = np.nan

        if "tds_ppm" in water_r.columns:
            water_r["tds"] = water_r["tds_ppm"]
            if "conductivity" not in water_r.columns:
                water_r["conductivity"] = water_r["tds_ppm"] / 0.65
        elif "tds" not in water_r.columns:
            water_r["tds"] = np.nan
            if "conductivity" not in water_r.columns:
                water_r["conductivity"] = np.nan

    if rain.empty:
        rain_r = pd.DataFrame(index=idx)
    else:
        rain_aligned = rain.copy()
        if rain_aligned.index.tz is None and idx.tz is not None:
            rain_aligned.index = rain_aligned.index.tz_localize("UTC")
        elif rain_aligned.index.tz is not None and idx.tz is None:
            rain_aligned.index = rain_aligned.index.tz_convert(None)
        rain_r = rain_aligned.select_dtypes("number").reindex(idx, method="ffill")

    fused = pd.concat([mech_r, water_r, rain_r], axis=1)

    # Carry boolean columns from water if present
    water_bool = water.select_dtypes("bool")
    if not water_bool.empty:
        water_bool_r = water_bool.resample(COMMON_FREQ).min().reindex(idx)
        fused = pd.concat([fused, water_bool_r], axis=1)

    return fused.ffill()


def _zscore(series, stats):
    if stats["std"] == 0 or np.isnan(stats["std"]):
        return pd.Series(0.0, index=series.index)
    return (series - stats["mean"]) / stats["std"]


def add_features(fused, baseline):
    """Rolling stats, lag features, Water Aggression Index, Pump Stress Index, and availability flags."""
    df = fused.copy()

    # Rolling features for any available core signals
    rolling_cols = [c for c in CORE_SIGNALS if c in df.columns]
    for col in rolling_cols:
        for label, window in ROLLING_WINDOWS.items():
            df[f"{col}_roll_mean_{label}"] = df[col].rolling(window, min_periods=1).mean()
            df[f"{col}_roll_std_{label}"] = df[col].rolling(window, min_periods=1).std()

    # Lag features
    lag_cols = [c for c in LAG_COLUMNS if c in df.columns]
    for col in lag_cols:
        for label, steps in LAG_STEPS.items():
            df[f"{col}_lag_{label}"] = df[col].shift(steps)

    # Water Aggression Index (WAI)
    wai_components = []
    if "pH" in df.columns and "pH_dev" in baseline and df["pH"].notna().any():
        ph_dev = (df["pH"] - 7.0).abs()
        wai_components.append(_zscore(ph_dev, baseline["pH_dev"]))

    if "turbidity" in df.columns and "turbidity" in baseline and df["turbidity"].notna().any():
        wai_components.append(_zscore(df["turbidity"], baseline["turbidity"]))

    if "conductivity" in df.columns and "conductivity" in baseline and df["conductivity"].notna().any():
        wai_components.append(_zscore(df["conductivity"], baseline["conductivity"]))

    df["wai_components_used"] = float(len(wai_components))
    df["wai_available"] = bool(len(wai_components) >= 2)

    if len(wai_components) >= 2:
        df["water_aggression_index"] = sum(wai_components) / len(wai_components)
    else:
        df["water_aggression_index"] = np.nan

    # Pump Stress Index (PSI)
    needed_psi = ["vibration", "temperature", "current"]
    has_psi = all(c in df.columns and c in baseline and df[c].notna().any() for c in needed_psi)
    df["psi_available"] = has_psi

    if has_psi:
        df["pump_stress_index"] = (
            _zscore(df["vibration"], baseline["vibration"])
            + _zscore(df["temperature"], baseline["temperature"])
            + _zscore(df["current"], baseline["current"])
        ) / 3.0
    else:
        df["pump_stress_index"] = np.nan

    # Availability & Quality Flags
    pump_id = df["pump_id"].iloc[0] if "pump_id" in df.columns else "test"
    df["placeholder_pump_id"] = bool(pump_id == "test")
    df["weather_available"] = bool("rainfall_mm" in df.columns and df["rainfall_mm"].notna().any())
    df["calibrated_inputs"] = bool("pH" in df.columns and df["pH"].notna().any() and "turbidity" in df.columns and df["turbidity"].notna().any())

    return df


def process_window(mech, water, rain, new_start, new_end, baseline):
    """Features for the 5-min bins in [new_start, new_end).
    mech/water/rain must contain raw rows from (new_start - LOOKBACK) onward."""
    mech, water, rain = preprocess(mech), preprocess(water), preprocess(rain)
    fetch_start = (new_start - LOOKBACK).floor(COMMON_FREQ)
    fused = fuse(mech, water, rain, fetch_start, new_end - BIN)
    feats = add_features(fused, baseline)
    return feats[feats.index >= new_start]
