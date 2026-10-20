"""
pipeline.py

Reusable processing functions for Component B. No file or database I/O in
here, so the same code works on a CSV batch or on live data from InfluxDB.

  preprocess(df)                    remove duplicate timestamps, null impossible values
  fuse(mech, water, rain, a, b)     resample to a common 5-min grid and merge
  add_features(fused, baseline)     rolling stats, lag features, WAI, PSI
  process_window(...)               all of the above for one time window

WAI / PSI use FIXED baseline mean/std (baseline_stats.json), so a row's score
never changes when new data arrives.
"""

from paths import DATA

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
    "turbidity": (0, None),
    "conductivity": (0, None),
    "vibration": (0, None),
    "temperature": (-10, 150),
    "current": (0, None),
    "rainfall_mm": (0, None),
}

RAW_COLUMNS = ["vibration", "temperature", "current", "pH", "turbidity", "conductivity",
               "rainfall_mm", "temperature_max_c", "temperature_min_c", "humidity_mean_pct"]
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
    """Merge the three sources onto one 5-min grid from `start` to `end` (inclusive).
    Bins with no data are forward-filled, same as the batch pipeline."""
    idx = pd.date_range(start, end, freq=COMMON_FREQ)

    mech_r = mech.select_dtypes("number").resample(COMMON_FREQ).mean().reindex(idx)
    water_r = water.select_dtypes("number").resample(COMMON_FREQ).mean().reindex(idx)

    if rain.empty:
        rain_r = pd.DataFrame(index=idx)
    else:
        rain_r = rain.select_dtypes("number").reindex(idx, method="ffill")

    fused = pd.concat([mech_r, water_r, rain_r], axis=1)
    return fused.reindex(columns=RAW_COLUMNS).ffill()


def _zscore(series, stats):
    return (series - stats["mean"]) / stats["std"]


def add_features(fused, baseline):
    """Rolling stats, lag features, Water Aggression Index, Pump Stress Index."""
    df = fused.copy()

    for col in ROLLING_COLUMNS:
        for label, window in ROLLING_WINDOWS.items():
            df[f"{col}_roll_mean_{label}"] = df[col].rolling(window, min_periods=1).mean()
            df[f"{col}_roll_std_{label}"] = df[col].rolling(window, min_periods=1).std()

    for col in LAG_COLUMNS:
        for label, steps in LAG_STEPS.items():
            df[f"{col}_lag_{label}"] = df[col].shift(steps)

    ph_dev = (df["pH"] - 7.0).abs()
    df["water_aggression_index"] = (
        _zscore(ph_dev, baseline["pH_dev"])
        + _zscore(df["turbidity"], baseline["turbidity"])
        + _zscore(df["conductivity"], baseline["conductivity"])
    ) / 3
    df["pump_stress_index"] = (
        _zscore(df["vibration"], baseline["vibration"])
        + _zscore(df["temperature"], baseline["temperature"])
        + _zscore(df["current"], baseline["current"])
    ) / 3
    return df


def process_window(mech, water, rain, new_start, new_end, baseline):
    """Features for the 5-min bins in [new_start, new_end).
    mech/water/rain must contain raw rows from (new_start - LOOKBACK) onward."""
    mech, water, rain = preprocess(mech), preprocess(water), preprocess(rain)
    fetch_start = (new_start - LOOKBACK).floor(COMMON_FREQ)
    fused = fuse(mech, water, rain, fetch_start, new_end - BIN)
    feats = add_features(fused, baseline)
    return feats[feats.index >= new_start]