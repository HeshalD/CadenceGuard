"""
AquaGuard - Synthetic Component B Output Generator (Phase A Pipeline Rehearsal Data)
=====================================================================================
Generates a synthetic, hourly, time-aligned, fused feature set that mimics what
Component B (Data Fusion & Feature Engineering Pipeline) would hand off to
Component C, per the AquaGuard Component B and Component C technical procedure
documents. Maintenance-log-derived features are intentionally excluded from the
training feature sets (project decision) - the log file is reference-only.

Outputs (CSV, written next to this script):
  1. aquaguard_fused_dataset_full.csv      -> full fused feature set (Variant 3 input)
  2. variant1_mechanical_only.csv          -> Component C Variant 1 (A1 data only)
  3. variant2_mechanical_water_quality.csv -> Component C Variant 2 (A1 + A2 data)
  4. variant3_fully_fused.csv              -> Component C Variant 3 (A1+A2+weather+B features)
  5. maintenance_logs_REFERENCE_ONLY_not_used_in_training.csv
"""

import numpy as np
import pandas as pd
from pathlib import Path

RNG = np.random.default_rng(42)
OUT_DIR = Path(__file__).resolve().parent

START = pd.Timestamp("2026-03-01 00:00:00")
HORIZON_DAYS = 90
FREQ = "1h"
timestamps = pd.date_range(START, periods=HORIZON_DAYS * 24, freq=FREQ)
N = len(timestamps)

PUMPS = {
    "PUMP_01": {"scenario": "normal",     "onset_day": None, "failure_day": None},
    "PUMP_02": {"scenario": "mechanical", "onset_day": 45,   "failure_day": 120},
    "PUMP_03": {"scenario": "chemical",   "onset_day": 35,   "failure_day": 104},
    "PUMP_04": {"scenario": "mechanical", "onset_day": 25,   "failure_day": 94},
}


def simulate_rainfall(n_hours, rng):
    days = n_hours // 24
    rainfall = np.zeros(n_hours)
    for d in range(days):
        if rng.random() < 0.32:
            total_mm = rng.exponential(scale=18.0)
            total_mm = min(total_mm, 120.0)
            start_hour = rng.integers(0, 20)
            duration = rng.integers(2, 7)
            pulse = np.abs(rng.normal(1.0, 0.3, duration))
            pulse = pulse / pulse.sum() * total_mm
            for i, val in enumerate(pulse):
                idx = d * 24 + start_hour + i
                if idx < n_hours:
                    rainfall[idx] += val
    return rainfall


def simulate_humidity(rainfall, n_hours, rng):
    hours = np.arange(n_hours) % 24
    diurnal = 65 + 15 * np.cos((hours - 4) / 24 * 2 * np.pi)
    rain_boost = np.convolve(rainfall, np.ones(6) / 6, mode="same") * 0.8
    noise = rng.normal(0, 3, n_hours)
    return np.clip(diurnal + rain_boost + noise, 30, 100)


def degradation_level(day_array, onset_day, failure_day):
    if onset_day is None:
        return np.zeros_like(day_array, dtype=float)
    span = failure_day - onset_day
    mask = day_array >= onset_day
    progress = np.clip((day_array - onset_day) / span, 0, 1)
    return np.where(mask, progress ** 1.6, 0.0)


def generate_pump(pump_id, cfg, timestamps, rng):
    n = len(timestamps)
    day_idx = (timestamps - timestamps[0]).days.values.astype(float) + \
              (timestamps.hour.values / 24.0)
    hour_of_day = timestamps.hour.values

    rainfall = simulate_rainfall(n, rng)
    humidity = simulate_humidity(rainfall, n, rng)

    scenario = cfg["scenario"]
    onset, fail = cfg["onset_day"], cfg["failure_day"]
    deg = degradation_level(day_idx, onset, fail)

    rainfall_smoothed_6h = pd.Series(rainfall).rolling(6, min_periods=1).sum().values
    turbidity = 4.0 + 0.35 * rainfall_smoothed_6h + rng.normal(0, 1.3, n)
    ph = 7.2 - 0.01 * rainfall_smoothed_6h + rng.normal(0, 0.16, n)
    conductivity = 380 + 2.5 * pd.Series(rainfall_smoothed_6h).shift(6).fillna(0).values \
        + rng.normal(0, 16, n)
    flow = 120 + 25 * np.sin((hour_of_day - 7) / 24 * 2 * np.pi) + rng.normal(0, 4, n)
    flow = np.clip(flow, 20, None)

    if scenario == "chemical":
        turbidity += deg * 40
        ph -= deg * 1.1
        conductivity += deg * 350
        mech_boost_from_chem = np.roll(deg, 24 * 4) * 0.6
        mech_boost_from_chem[: 24 * 4] = 0
    else:
        mech_boost_from_chem = np.zeros(n)

    turbidity = np.clip(turbidity, 0.5, None)
    ph = np.clip(ph, 4.5, 9.0)
    conductivity = np.clip(conductivity, 100, None)

    wai = 0.4 * (np.abs(ph - 7.0) / 2.5 * 100) + \
          0.35 * np.clip(turbidity / 50 * 100, 0, 100) + \
          0.25 * np.clip((conductivity - 200) / 600 * 100, 0, 100)
    wai = np.clip(wai, 0, 100)

    vib_base = 0.15 + 0.01 * np.sin((hour_of_day) / 24 * 2 * np.pi)
    mech_deg = deg if scenario == "mechanical" else 0.0
    total_mech_stress = np.clip(np.asarray(mech_deg) + mech_boost_from_chem, 0, 1)

    vibration_rms = vib_base + total_mech_stress * 0.9 + rng.normal(0, 0.06, n)
    vibration_peak_freq = 50 + total_mech_stress * 35 + rng.normal(0, 4.5, n)
    temperature = 34 + total_mech_stress * 18 + rng.normal(0, 1.8, n)
    acoustic = 58 + total_mech_stress * 22 + rng.normal(0, 3.6, n)
    current = 4.0 + total_mech_stress * 2.3 + rng.normal(0, 0.26, n)

    vibration_rms = np.clip(vibration_rms, 0.05, None)

    df = pd.DataFrame({
        "pump_id": pump_id,
        "timestamp": timestamps,
        "vibration_rms_g": vibration_rms.round(4),
        "vibration_peak_freq_hz": vibration_peak_freq.round(2),
        "temperature_c": temperature.round(2),
        "acoustic_level_db": acoustic.round(2),
        "current_draw_a": current.round(3),
        "ph": ph.round(3),
        "turbidity_ntu": turbidity.round(2),
        "conductivity_us_cm": conductivity.round(1),
        "flow_lmin": flow.round(1),
        "water_aggression_index": wai.round(2),
        "rainfall_mm": rainfall.round(2),
        "humidity_pct": humidity.round(1),
        "_deg_ground_truth": deg,
        "_day_idx": day_idx,
    })
    return df


def engineer_features(df):
    df = df.sort_values("timestamp").reset_index(drop=True)

    df["vibration_rms_roll_mean_6h"] = df["vibration_rms_g"].rolling(6, min_periods=1).mean().round(4)
    df["vibration_rms_roll_std_6h"] = df["vibration_rms_g"].rolling(6, min_periods=1).std().fillna(0).round(4)
    df["turbidity_roll_mean_24h"] = df["turbidity_ntu"].rolling(24, min_periods=1).mean().round(2)
    df["ph_roll_mean_24h"] = df["ph"].rolling(24, min_periods=1).mean().round(3)

    df["rainfall_lag_24h"] = df["rainfall_mm"].shift(24).fillna(0).round(2)
    df["turbidity_lag_6h"] = df["turbidity_ntu"].shift(6).bfill().round(2)
    df["ph_lag_6h"] = df["ph"].shift(6).bfill().round(3)
    df["water_aggression_index_lag_24h"] = df["water_aggression_index"].shift(24).bfill().round(2)

    trailing_rain_72h = df["rainfall_mm"].rolling(72, min_periods=1).sum()
    df["turbidity_baseline_expected"] = (4.0 + 0.30 * trailing_rain_72h / 3).round(2)
    df["turbidity_deviation_from_baseline"] = (df["turbidity_ntu"] - df["turbidity_baseline_expected"]).round(2)

    mech_composite = (df["vibration_rms_g"] / df["vibration_rms_g"].iloc[:24 * 7].mean()
                       + df["acoustic_level_db"] / df["acoustic_level_db"].iloc[:24 * 7].mean()
                       + df["current_draw_a"] / df["current_draw_a"].iloc[:24 * 7].mean()
                       + df["temperature_c"] / df["temperature_c"].iloc[:24 * 7].mean()) / 4
    mech_score = np.clip((mech_composite - 1.0) * 100, 0, None)
    df["pump_stress_index"] = (0.6 * mech_score + 0.4 * df["water_aggression_index"]).clip(0, 100).round(2)

    return df


def add_labels(df, scenario, onset_day, failure_day, rng):
    if failure_day is None:
        df["RUL_days"] = np.clip(145 - df["_day_idx"], 0, 90).round(2)
        df["right_censored"] = True
        df["failure_mode_label"] = "Normal"
    else:
        rul = (failure_day - df["_day_idx"]).round(2)
        df["RUL_days"] = rul.clip(lower=0, upper=90)
        df["right_censored"] = df["_day_idx"] > failure_day
        label = np.where(
            df["_day_idx"] < onset_day, "Normal",
            "Mechanical" if scenario == "mechanical" else "Chemical",
        )
        df["failure_mode_label"] = label

    df["anomaly_label"] = (df["_deg_ground_truth"] > 0.30).astype(int)
    return df


def assign_time_split(df):
    """Time-based train/val/test split (70/15/15), computed on the pump's
    ACTUAL final timeline (i.e. after any failure-truncation), so every pump
    - even one that fails early - gets all three splits represented."""
    n = len(df)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    split = np.array(["train"] * n_train + ["val"] * n_val + ["test"] * (n - n_train - n_val))
    df = df.copy()
    df["data_split"] = split
    return df


all_frames = []
maintenance_rows = []

for pump_id, cfg in PUMPS.items():
    raw = generate_pump(pump_id, cfg, timestamps, RNG)
    feat = engineer_features(raw)
    feat = add_labels(feat, cfg["scenario"], cfg["onset_day"], cfg["failure_day"], RNG)

    if cfg["failure_day"] is not None:
        feat = feat[feat["_day_idx"] <= cfg["failure_day"]].reset_index(drop=True)
        feat = assign_time_split(feat)
        maintenance_rows.append({
            "pump_id": pump_id,
            "degradation_onset_date": (START + pd.Timedelta(days=cfg["onset_day"])).date().isoformat(),
            "failure_date": (START + pd.Timedelta(days=cfg["failure_day"])).date().isoformat(),
            "failure_mode": "Mechanical" if cfg["scenario"] == "mechanical" else "Chemical",
            "engineer_notes": (
                "Bearing wear / imbalance confirmed on inspection; vibration and acoustic "
                "trend rose steadily over ~3-4 weeks prior to failure."
                if cfg["scenario"] == "mechanical" else
                "Corrosion/scaling confirmed on impeller; turbidity and conductivity "
                "trended upward for ~3-4 weeks prior to failure, mechanical symptoms lagged by ~4 days."
            ),
        })
    else:
        feat = assign_time_split(feat)
        maintenance_rows.append({
            "pump_id": pump_id,
            "degradation_onset_date": "",
            "failure_date": "",
            "failure_mode": "None (healthy throughout observation window)",
            "engineer_notes": "No failure observed in this data window; right-censored for RUL purposes.",
        })

    all_frames.append(feat)

full_df = pd.concat(all_frames, ignore_index=True)
full_df = full_df.drop(columns=["_deg_ground_truth", "_day_idx"])

id_cols = ["pump_id", "timestamp"]
label_cols = ["RUL_days", "right_censored", "failure_mode_label", "anomaly_label", "data_split"]

a1_cols = ["vibration_rms_g", "vibration_peak_freq_hz", "temperature_c",
           "acoustic_level_db", "current_draw_a"]
a1_engineered = ["vibration_rms_roll_mean_6h", "vibration_rms_roll_std_6h"]

a2_cols = ["ph", "turbidity_ntu", "conductivity_us_cm", "flow_lmin", "water_aggression_index"]

weather_and_b_cols = [
    "rainfall_mm", "humidity_pct",
    "turbidity_roll_mean_24h", "ph_roll_mean_24h",
    "rainfall_lag_24h", "turbidity_lag_6h", "ph_lag_6h", "water_aggression_index_lag_24h",
    "turbidity_baseline_expected", "turbidity_deviation_from_baseline",
    "pump_stress_index",
]

variant1 = full_df[id_cols + a1_cols + a1_engineered + label_cols].copy()
variant2 = full_df[id_cols + a1_cols + a1_engineered + a2_cols + label_cols].copy()
variant3 = full_df[id_cols + a1_cols + a1_engineered + a2_cols + weather_and_b_cols + label_cols].copy()

maintenance_df = pd.DataFrame(maintenance_rows)

full_df.to_csv(OUT_DIR / "aquaguard_fused_dataset_full.csv", index=False)
variant1.to_csv(OUT_DIR / "variant1_mechanical_only.csv", index=False)
variant2.to_csv(OUT_DIR / "variant2_mechanical_water_quality.csv", index=False)
variant3.to_csv(OUT_DIR / "variant3_fully_fused.csv", index=False)
maintenance_df.to_csv(OUT_DIR / "maintenance_logs_REFERENCE_ONLY_not_used_in_training.csv", index=False)

print("Rows per pump:")
print(full_df.groupby("pump_id").size())
print("\nfailure_mode_label distribution:")
print(full_df["failure_mode_label"].value_counts())
print("\nSplit coverage per pump:")
print(full_df.groupby(["pump_id", "data_split"]).size().unstack(fill_value=0))
print("\nShapes:", full_df.shape, variant1.shape, variant2.shape, variant3.shape)
