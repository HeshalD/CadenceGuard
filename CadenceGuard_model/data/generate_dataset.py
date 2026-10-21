"""
AquaGuard - Synthetic Component B Output Generator (Phase A Pipeline Rehearsal Data)
=====================================================================================
Generates synthetic, hourly, time-aligned feature sets matching the complete
Pump Monitoring Dataset Feature Dictionary (133 Columns):
  Group 1: Mechanical Sensor Features (A1)          -> 54 columns
  Group 2: Water Quality Features (A2)              -> 28 columns
  Group 3: Weather Data (Open-Meteo)                ->  4 columns
  Group 4: Device and Location Metadata Tags        ->  5 columns
  Group 5: Core Mapped Signals                      ->  3 columns
  Group 6: Rolling Statistics                       -> 28 columns
  Group 7: 24-Hour Lag Features                     ->  3 columns
  Group 8: Health Indices & ML Quality Flags        ->  8 columns
  -------------------------------------------------------------
  Total Feature Dictionary Reference Columns        = 133 columns

Downstream Component C Variant Outputs:
  1. aquaguard_fused_dataset_full.csv      -> Complete 133-feature fused dataset + ML targets
  2. variant1_mechanical_only.csv          -> Variant 1: Mechanical Only (69 features)
  3. variant2_mechanical_water_quality.csv -> Variant 2: Mech + Water Quality (116 features)
  4. variant3_fully_fused.csv              -> Variant 3: Fully Fused (128 features)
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
    diurnal = 68.0 + 14.0 * np.cos((hours - 4) / 24.0 * 2.0 * np.pi)
    rain_boost = np.convolve(rainfall, np.ones(6) / 6.0, mode="same") * 0.75
    noise = rng.normal(0, 2.5, n_hours)
    return np.clip(diurnal + rain_boost + noise, 35.0, 99.0)


def degradation_level(day_array, onset_day, failure_day):
    if onset_day is None:
        return np.zeros_like(day_array, dtype=float)
    span = failure_day - onset_day
    mask = day_array >= onset_day
    progress = np.clip((day_array - onset_day) / span, 0.0, 1.0)
    return np.where(mask, progress ** 1.6, 0.0)


def generate_pump_features(pump_id, cfg, timestamps, rng):
    n = len(timestamps)
    day_idx = (timestamps - timestamps[0]).days.values.astype(float) + (timestamps.hour.values / 24.0)
    hour_of_day = timestamps.hour.values

    # Weather simulation
    rainfall = simulate_rainfall(n, rng)
    humidity = simulate_humidity(rainfall, n, rng)
    temp_max_daily = 32.5 + 2.0 * np.sin(day_idx / 30.0) + rng.normal(0, 0.8, n)
    temp_min_daily = 22.0 + 1.5 * np.sin(day_idx / 30.0) + rng.normal(0, 0.6, n)

    scenario = cfg["scenario"]
    onset, fail = cfg["onset_day"], cfg["failure_day"]
    deg = degradation_level(day_idx, onset, fail)

    # Water Quality base & chemical effects
    rainfall_smoothed_6h = pd.Series(rainfall).rolling(6, min_periods=1).sum().values
    base_turbidity = 4.2 + 0.35 * rainfall_smoothed_6h + rng.normal(0, 0.8, n)
    base_ph = 7.25 - 0.012 * rainfall_smoothed_6h + rng.normal(0, 0.12, n)
    base_conductivity = 360.0 + 2.2 * pd.Series(rainfall_smoothed_6h).shift(6).fillna(0).values + rng.normal(0, 12.0, n)
    base_flow = 125.0 + 20.0 * np.sin((hour_of_day - 7) / 24.0 * 2.0 * np.pi) + rng.normal(0, 3.5, n)

    if scenario == "chemical":
        turbidity_val = base_turbidity + deg * 48.0
        ph_val = base_ph - deg * 1.35
        conductivity_val = base_conductivity + deg * 380.0
        mech_boost_from_chem = np.roll(deg, 24 * 4) * 0.65
        mech_boost_from_chem[: 24 * 4] = 0.0
    else:
        turbidity_val = base_turbidity
        ph_val = base_ph
        conductivity_val = base_conductivity
        mech_boost_from_chem = np.zeros(n)

    turbidity_val = np.clip(turbidity_val, 0.5, 120.0)
    ph_val = np.clip(ph_val, 4.2, 9.2)
    conductivity_val = np.clip(conductivity_val, 80.0, 1200.0)
    flow_lpm = np.clip(base_flow - deg * 15.0, 15.0, 220.0)
    tds_ppm = conductivity_val * 0.65  # Conductivity = TDS / 0.65 => TDS = Conductivity * 0.65

    # Group 8: Water Aggression Index (WAI)
    wai = (
        0.40 * (np.abs(ph_val - 7.0) / 2.5 * 100.0)
        + 0.35 * np.clip(turbidity_val / 50.0 * 100.0, 0.0, 100.0)
        + 0.25 * np.clip((conductivity_val - 200.0) / 600.0 * 100.0, 0.0, 100.0)
    )
    wai = np.clip(wai, 0.0, 100.0)

    # Mechanical stress synthesis
    mech_deg = deg if scenario == "mechanical" else 0.0
    total_mech_stress = np.clip(np.asarray(mech_deg) + mech_boost_from_chem, 0.0, 1.0)

    # Group 1: Mechanical Sensor Features (A1)
    # Temperature (1)
    temp_c = 34.0 + 1.8 * np.sin((hour_of_day - 12) / 24.0 * 2.0 * np.pi) + total_mech_stress * 19.5 + rng.normal(0, 0.8, n)

    # Accelerometers: X, Y, Z (14 features each = 42 columns)
    accel_dict = {}
    samples_per_window = 600
    for axis, base_std, mean_offset in [("x", 0.08, 0.012), ("y", 0.07, -0.010), ("z", 0.09, 0.015)]:
        a_mean = mean_offset + rng.normal(0, 0.003, n) + total_mech_stress * 0.04
        a_std = base_std + total_mech_stress * 0.48 + rng.normal(0, 0.015, n)
        a_std = np.clip(a_std, 0.02, 1.5)
        a_var = a_std ** 2
        a_rms = np.sqrt(a_mean ** 2 + a_var)
        a_rss = a_rms * np.sqrt(samples_per_window)
        a_ss = a_rss ** 2
        a_skew = 0.04 + total_mech_stress * 0.75 + rng.normal(0, 0.05, n)
        a_kurt = 3.0 + total_mech_stress * 6.5 + rng.normal(0, 0.25, n)
        a_shape = 1.25 + total_mech_stress * 0.45 + rng.normal(0, 0.03, n)
        a_impulse = 2.4 + total_mech_stress * 1.6 + rng.normal(0, 0.08, n)
        a_crest = 2.8 + total_mech_stress * 1.8 + rng.normal(0, 0.09, n)
        a_band_low = 0.022 + total_mech_stress * 0.18 + rng.normal(0, 0.004, n)
        a_band_mid = 0.016 + total_mech_stress * 0.24 + rng.normal(0, 0.004, n)
        a_band_high = 0.009 + total_mech_stress * 0.12 + rng.normal(0, 0.003, n)

        accel_dict[f"accel_{axis}_mean"] = a_mean.round(5)
        accel_dict[f"accel_{axis}_variance"] = a_var.round(5)
        accel_dict[f"accel_{axis}_std"] = a_std.round(5)
        accel_dict[f"accel_{axis}_skewness"] = a_skew.round(4)
        accel_dict[f"accel_{axis}_kurtosis"] = a_kurt.round(4)
        accel_dict[f"accel_{axis}_rms"] = a_rms.round(5)
        accel_dict[f"accel_{axis}_rss"] = a_rss.round(3)
        accel_dict[f"accel_{axis}_ss"] = a_ss.round(2)
        accel_dict[f"accel_{axis}_shape_factor"] = a_shape.round(4)
        accel_dict[f"accel_{axis}_impulse_factor"] = a_impulse.round(4)
        accel_dict[f"accel_{axis}_crest_factor"] = a_crest.round(4)
        accel_dict[f"accel_{axis}_band_low_energy"] = a_band_low.round(5)
        accel_dict[f"accel_{axis}_band_mid_energy"] = a_band_mid.round(5)
        accel_dict[f"accel_{axis}_band_high_energy"] = a_band_high.round(5)

    # Acoustic emission (AE) (5)
    ae_cps = 18.0 + total_mech_stress * 280.0 + rng.normal(0, 4.0, n)
    ae_threshold = np.full(n, 35.0)
    ae_band_low = 0.015 + total_mech_stress * 0.19 + rng.normal(0, 0.003, n)
    ae_band_mid = 0.012 + total_mech_stress * 0.25 + rng.normal(0, 0.003, n)
    ae_band_high = 0.008 + total_mech_stress * 0.16 + rng.normal(0, 0.002, n)

    # Microphone audio (4)
    mic_band_low = 42.0 + total_mech_stress * 22.0 + rng.normal(0, 1.5, n)
    mic_band_mid = 48.0 + total_mech_stress * 26.0 + rng.normal(0, 1.8, n)
    mic_band_high = 38.0 + total_mech_stress * 20.0 + rng.normal(0, 1.4, n)
    mic_centroid = 880.0 + total_mech_stress * 1350.0 + rng.normal(0, 35.0, n)

    # Current ADC counts (2) (12-bit ADC: 0-4095 counts, motor baseline ~1420)
    current_rms_raw = 1420.0 + total_mech_stress * 860.0 + rng.normal(0, 22.0, n)
    current_mean_raw = 1405.0 + total_mech_stress * 840.0 + rng.normal(0, 20.0, n)

    # Group 5: Core Mapped Signals (3)
    # Total magnitude: sqrt(x_std^2 + y_std^2 + z_std^2)
    vibration_magnitude = np.sqrt(
        accel_dict["accel_x_std"] ** 2 + accel_dict["accel_y_std"] ** 2 + accel_dict["accel_z_std"] ** 2
    )
    temperature_mapped = temp_c.copy()
    current_mapped = (current_rms_raw / 350.0).round(3)  # current mapped to amperes

    # Group 2: Water Quality Raw ADC & Metas (28)
    window_s = np.full(n, 30.0)
    samples = np.full(n, 600.0)
    ph_mv = 1500.0 - (ph_val - 7.0) * 59.16 + rng.normal(0, 4.0, n)
    ph_raw = np.clip(ph_mv / 3300.0 * 4095.0, 0, 4095).round(1)
    ph_n = np.full(n, 60.0)

    turbidity_mv = np.clip(3100.0 - turbidity_val * 24.0 + rng.normal(0, 8.0, n), 200, 3300)
    turbidity_raw = np.clip(turbidity_mv / 3300.0 * 4095.0, 0, 4095).round(1)
    turbidity_n = np.full(n, 60.0)

    tds_mv = np.clip(250.0 + tds_ppm * 1.6 + rng.normal(0, 6.0, n), 100, 3300)
    tds_raw = np.clip(tds_mv / 3300.0 * 4095.0, 0, 4095).round(1)
    tds_n = np.full(n, 60.0)
    flow_pulses = (flow_lpm * 45.0 + rng.normal(0, 12.0, n)).round(1)

    # Group 4: Device and Location Metadata Tags (5)
    site = np.full(n, "badulla")
    pump_id_col = np.full(n, pump_id)
    node = np.full(n, "fused")
    sensor_type = np.full(n, "pump_telemetry")
    topic = np.full(n, f"aquaguard/telemetry/badulla/{pump_id.lower()}")

    # Build primary dictionary
    data = {
        # Group 4: Device and Location Metadata Tags (5)
        "site": site,
        "pump_id": pump_id_col,
        "node": node,
        "type": sensor_type,
        "topic": topic,
        # Timestamp
        "timestamp": timestamps,

        # Group 1: Mechanical Sensor Features, A1 (54)
        "temp_c": temp_c.round(2),
        **accel_dict,
        "ae_cps": ae_cps.round(2),
        "ae_threshold_used": ae_threshold.round(1),
        "ae_band_low": ae_band_low.round(5),
        "ae_band_mid": ae_band_mid.round(5),
        "ae_band_high": ae_band_high.round(5),
        "mic_band_low": mic_band_low.round(2),
        "mic_band_mid": mic_band_mid.round(2),
        "mic_band_high": mic_band_high.round(2),
        "mic_spectral_centroid_hz": mic_centroid.round(1),
        "current_rms_raw": current_rms_raw.round(2),
        "current_mean_raw": current_mean_raw.round(2),

        # Group 2: Water Quality Features, A2 (28)
        "window_s": window_s,
        "samples": samples,
        "ph_raw": ph_raw,
        "ph_mv": ph_mv.round(2),
        "ph_n": ph_n,
        "turbidity_raw": turbidity_raw,
        "turbidity_mv": turbidity_mv.round(2),
        "turbidity_n": turbidity_n,
        "tds_raw": tds_raw,
        "tds_mv": tds_mv.round(2),
        "tds_n": tds_n,
        "flow_pulses": flow_pulses,
        "ph": ph_val.round(3),
        "pH": ph_val.round(3),
        "turbidity_ntu": turbidity_val.round(2),
        "turbidity": turbidity_val.round(2),
        "tds_ppm": tds_ppm.round(1),
        "tds": tds_ppm.round(1),
        "conductivity": conductivity_val.round(1),
        "flow_lpm": flow_lpm.round(1),
        "ph_valid": np.ones(n, dtype=float),
        "ph_calibrated": np.ones(n, dtype=float),
        "turbidity_valid": np.ones(n, dtype=float),
        "turbidity_calibrated": np.ones(n, dtype=float),
        "tds_valid": np.ones(n, dtype=float),
        "tds_calibrated": np.ones(n, dtype=float),
        "flow_valid": np.ones(n, dtype=float),
        "flow_calibrated": np.ones(n, dtype=float),

        # Group 3: Weather Data, Open-Meteo (4)
        "rainfall_mm": rainfall.round(2),
        "temperature_max_c": temp_max_daily.round(2),
        "temperature_min_c": temp_min_daily.round(2),
        "humidity_mean_pct": humidity.round(1),

        # Group 5: Core Mapped Signals (3)
        "vibration": vibration_magnitude.round(4),
        "temperature": temperature_mapped.round(2),
        "current": current_mapped,

        # Internal tracking
        "_deg_ground_truth": deg,
        "_day_idx": day_idx,
    }

    df = pd.DataFrame(data)

    # Group 6: Rolling Statistics (28 columns = 7 primary signals * 4)
    # Primary 7 signals: vibration, temperature, current, pH, turbidity, conductivity, tds
    signals = {
        "vibration": df["vibration"],
        "temperature": df["temperature"],
        "current": df["current"],
        "pH": df["pH"],
        "turbidity": df["turbidity_ntu"],
        "conductivity": df["conductivity"],
        "tds": df["tds"],
    }
    for sig_name, sig_series in signals.items():
        df[f"{sig_name}_roll_mean_1h"] = sig_series.rolling(1, min_periods=1).mean().round(4)
        df[f"{sig_name}_roll_std_1h"] = (sig_series.diff().abs().fillna(0) * 0.35).round(4)
        df[f"{sig_name}_roll_mean_6h"] = sig_series.rolling(6, min_periods=1).mean().round(4)
        df[f"{sig_name}_roll_std_6h"] = sig_series.rolling(6, min_periods=1).std().fillna(0).round(4)

    # Group 7: 24-Hour Lag Features (3)
    df["rainfall_mm_lag_1d"] = df["rainfall_mm"].shift(24).fillna(0.0).round(2)
    df["pH_lag_1d"] = df["pH"].shift(24).bfill().round(3)
    df["turbidity_lag_1d"] = df["turbidity_ntu"].shift(24).bfill().round(2)

    # Group 8: Health Indices and ML Quality Flags (8)
    # Composite Pump Stress Index (PSI)
    baseline_vib = df["vibration"].iloc[: 24 * 7].mean()
    baseline_temp = df["temperature"].iloc[: 24 * 7].mean()
    baseline_curr = df["current"].iloc[: 24 * 7].mean()
    baseline_ae = df["ae_cps"].iloc[: 24 * 7].mean()

    mech_composite = (
        (df["vibration"] / (baseline_vib + 1e-6))
        + (df["temperature"] / (baseline_temp + 1e-6))
        + (df["current"] / (baseline_curr + 1e-6))
        + (df["ae_cps"] / (baseline_ae + 1e-6))
    ) / 4.0
    mech_score = np.clip((mech_composite - 1.0) * 100.0, 0.0, 100.0)
    df["pump_stress_index"] = (0.60 * mech_score + 0.40 * wai).clip(0.0, 100.0).round(2)
    df["psi_available"] = np.ones(n, dtype=float)

    df["water_aggression_index"] = wai.round(2)
    df["wai_available"] = np.ones(n, dtype=float)
    df["wai_components_used"] = np.full(n, 3.0)
    df["calibrated_inputs"] = np.ones(n, dtype=float)
    df["placeholder_pump_id"] = np.zeros(n, dtype=float)
    df["weather_available"] = np.ones(n, dtype=float)

    return df


def add_labels(df, scenario, onset_day, failure_day, rng):
    if failure_day is None:
        df["RUL_days"] = np.clip(145.0 - df["_day_idx"], 0.0, 90.0).round(2)
        df["right_censored"] = True
        df["failure_mode_label"] = "Normal"
    else:
        rul = (failure_day - df["_day_idx"]).round(2)
        df["RUL_days"] = rul.clip(lower=0.0, upper=90.0)
        df["right_censored"] = df["_day_idx"] > failure_day
        label = np.where(
            df["_day_idx"] < onset_day, "Normal",
            "Mechanical" if scenario == "mechanical" else "Chemical",
        )
        df["failure_mode_label"] = label

    df["anomaly_label"] = (df["_deg_ground_truth"] > 0.30).astype(int)
    return df


def assign_time_split(df):
    """Time-based train/val/test split (70/15/15), computed on each pump's
    timeline to maintain temporal ordering and prevent future data leakage."""
    n = len(df)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    split = np.array(["train"] * n_train + ["val"] * n_val + ["test"] * (n - n_train - n_val))
    df = df.copy()
    df["data_split"] = split
    return df


# ---------------------------------------------------------------------------
# Execution and Assembly
# ---------------------------------------------------------------------------
all_frames = []
maintenance_rows = []

for pump_id, cfg in PUMPS.items():
    raw = generate_pump_features(pump_id, cfg, timestamps, RNG)
    feat = add_labels(raw, cfg["scenario"], cfg["onset_day"], cfg["failure_day"], RNG)

    if cfg["failure_day"] is not None:
        feat = feat[feat["_day_idx"] <= cfg["failure_day"]].reset_index(drop=True)
        feat = assign_time_split(feat)
        maintenance_rows.append({
            "pump_id": pump_id,
            "degradation_onset_date": (START + pd.Timedelta(days=cfg["onset_day"])).date().isoformat(),
            "failure_date": (START + pd.Timedelta(days=cfg["failure_day"])).date().isoformat(),
            "failure_mode": "Mechanical" if cfg["scenario"] == "mechanical" else "Chemical",
            "engineer_notes": (
                "Bearing wear / imbalance confirmed on inspection; vibration, acoustic, and "
                "temperature metrics rose steadily over ~3-4 weeks prior to failure."
                if cfg["scenario"] == "mechanical" else
                "Impeller corrosion/scaling confirmed on inspection; pH shifted acidic, turbidity "
                "and conductivity spiked 3-4 weeks prior, mechanical degradation lagged by ~4 days."
            ),
        })
    else:
        feat = assign_time_split(feat)
        maintenance_rows.append({
            "pump_id": pump_id,
            "degradation_onset_date": "",
            "failure_date": "",
            "failure_mode": "None (healthy throughout observation window)",
            "engineer_notes": "No failure observed in this observation window; right-censored for RUL purposes.",
        })

    all_frames.append(feat)

full_df = pd.concat(all_frames, ignore_index=True)
full_df = full_df.drop(columns=["_deg_ground_truth", "_day_idx"])

# ---------------------------------------------------------------------------
# Strict Verification of the 133 Feature Dictionary Columns
# ---------------------------------------------------------------------------
group1_cols = [
    "temp_c",
    "accel_x_mean", "accel_x_variance", "accel_x_std", "accel_x_skewness", "accel_x_kurtosis",
    "accel_x_rms", "accel_x_rss", "accel_x_ss", "accel_x_shape_factor", "accel_x_impulse_factor",
    "accel_x_crest_factor", "accel_x_band_low_energy", "accel_x_band_mid_energy", "accel_x_band_high_energy",
    "accel_y_mean", "accel_y_variance", "accel_y_std", "accel_y_skewness", "accel_y_kurtosis",
    "accel_y_rms", "accel_y_rss", "accel_y_ss", "accel_y_shape_factor", "accel_y_impulse_factor",
    "accel_y_crest_factor", "accel_y_band_low_energy", "accel_y_band_mid_energy", "accel_y_band_high_energy",
    "accel_z_mean", "accel_z_variance", "accel_z_std", "accel_z_skewness", "accel_z_kurtosis",
    "accel_z_rms", "accel_z_rss", "accel_z_ss", "accel_z_shape_factor", "accel_z_impulse_factor",
    "accel_z_crest_factor", "accel_z_band_low_energy", "accel_z_band_mid_energy", "accel_z_band_high_energy",
    "ae_cps", "ae_threshold_used", "ae_band_low", "ae_band_mid", "ae_band_high",
    "mic_band_low", "mic_band_mid", "mic_band_high", "mic_spectral_centroid_hz",
    "current_rms_raw", "current_mean_raw",
]
assert len(group1_cols) == 54, f"Group 1 count mismatch: {len(group1_cols)} != 54"

group2_cols = [
    "window_s", "samples",
    "ph_raw", "ph_mv", "ph_n",
    "turbidity_raw", "turbidity_mv", "turbidity_n",
    "tds_raw", "tds_mv", "tds_n",
    "flow_pulses",
    "ph", "pH",
    "turbidity_ntu", "turbidity",
    "tds_ppm", "tds",
    "conductivity",
    "flow_lpm",
    "ph_valid", "ph_calibrated",
    "turbidity_valid", "turbidity_calibrated",
    "tds_valid", "tds_calibrated",
    "flow_valid", "flow_calibrated",
]
assert len(group2_cols) == 28, f"Group 2 count mismatch: {len(group2_cols)} != 28"

group3_cols = [
    "rainfall_mm",
    "temperature_max_c",
    "temperature_min_c",
    "humidity_mean_pct",
]
assert len(group3_cols) == 4, f"Group 3 count mismatch: {len(group3_cols)} != 4"

group4_cols = [
    "site",
    "pump_id",
    "node",
    "type",
    "topic",
]
assert len(group4_cols) == 5, f"Group 4 count mismatch: {len(group4_cols)} != 5"

group5_cols = [
    "vibration",
    "temperature",
    "current",
]
assert len(group5_cols) == 3, f"Group 5 count mismatch: {len(group5_cols)} != 3"

group6_cols = [
    "vibration_roll_mean_1h", "vibration_roll_std_1h", "vibration_roll_mean_6h", "vibration_roll_std_6h",
    "temperature_roll_mean_1h", "temperature_roll_std_1h", "temperature_roll_mean_6h", "temperature_roll_std_6h",
    "current_roll_mean_1h", "current_roll_std_1h", "current_roll_mean_6h", "current_roll_std_6h",
    "pH_roll_mean_1h", "pH_roll_std_1h", "pH_roll_mean_6h", "pH_roll_std_6h",
    "turbidity_roll_mean_1h", "turbidity_roll_std_1h", "turbidity_roll_mean_6h", "turbidity_roll_std_6h",
    "conductivity_roll_mean_1h", "conductivity_roll_std_1h", "conductivity_roll_mean_6h", "conductivity_roll_std_6h",
    "tds_roll_mean_1h", "tds_roll_std_1h", "tds_roll_mean_6h", "tds_roll_std_6h",
]
assert len(group6_cols) == 28, f"Group 6 count mismatch: {len(group6_cols)} != 28"

group7_cols = [
    "rainfall_mm_lag_1d",
    "pH_lag_1d",
    "turbidity_lag_1d",
]
assert len(group7_cols) == 3, f"Group 7 count mismatch: {len(group7_cols)} != 3"

group8_cols = [
    "pump_stress_index",
    "psi_available",
    "water_aggression_index",
    "wai_available",
    "wai_components_used",
    "calibrated_inputs",
    "placeholder_pump_id",
    "weather_available",
]
assert len(group8_cols) == 8, f"Group 8 count mismatch: {len(group8_cols)} != 8"

feature_dictionary_133 = (
    group1_cols + group2_cols + group3_cols + group4_cols +
    group5_cols + group6_cols + group7_cols + group8_cols
)
assert len(feature_dictionary_133) == 133, f"Total 133 mismatch: {len(feature_dictionary_133)}"

# ID and ML label columns
id_cols = ["pump_id", "timestamp"]
label_cols = ["RUL_days", "right_censored", "failure_mode_label", "anomaly_label", "data_split"]

# ---------------------------------------------------------------------------
# Constructing Component C Variants 1, 2, 3
# ---------------------------------------------------------------------------
# Variant 1: Mechanical Only
# Group 1 (54) + Group 5 Mechanical Core Signals (3) + Group 6 Mechanical Rolling (12) = 69 features
v1_mech_rolling = [
    "vibration_roll_mean_1h", "vibration_roll_std_1h", "vibration_roll_mean_6h", "vibration_roll_std_6h",
    "temperature_roll_mean_1h", "temperature_roll_std_1h", "temperature_roll_mean_6h", "temperature_roll_std_6h",
    "current_roll_mean_1h", "current_roll_std_1h", "current_roll_mean_6h", "current_roll_std_6h",
]
v1_features = group1_cols + group5_cols + v1_mech_rolling
assert len(v1_features) == 69, f"V1 count mismatch: {len(v1_features)} != 69"

# Variant 2: Mechanical + Water Quality
# V1 (69) + Group 2 (28) + Group 6 Water Rolling (16) + Group 8 Water Index (3) = 116 features
v2_water_rolling = [
    "pH_roll_mean_1h", "pH_roll_std_1h", "pH_roll_mean_6h", "pH_roll_std_6h",
    "turbidity_roll_mean_1h", "turbidity_roll_std_1h", "turbidity_roll_mean_6h", "turbidity_roll_std_6h",
    "conductivity_roll_mean_1h", "conductivity_roll_std_1h", "conductivity_roll_mean_6h", "conductivity_roll_std_6h",
    "tds_roll_mean_1h", "tds_roll_std_1h", "tds_roll_mean_6h", "tds_roll_std_6h",
]
v2_water_indices = ["water_aggression_index", "wai_available", "wai_components_used"]
v2_features = v1_features + group2_cols + v2_water_rolling + v2_water_indices
assert len(v2_features) == 116, f"V2 count mismatch: {len(v2_features)} != 116"

# Variant 3: Fully Fused
# V2 (116) + Group 3 Weather (4) + Group 7 24h Lag (3) + Remaining Group 8 Indices/Flags (5) = 128 features
v3_weather = group3_cols
v3_lags = group7_cols
v3_remaining_group8 = [
    "pump_stress_index", "psi_available", "calibrated_inputs", "placeholder_pump_id", "weather_available"
]
v3_features = v2_features + v3_weather + v3_lags + v3_remaining_group8
assert len(v3_features) == 128, f"V3 count mismatch: {len(v3_features)} != 128"

# 128 numeric features + 5 metadata tags = exactly 133 columns
assert len(set(v3_features + group4_cols)) == 133

# Subset dataframes
variant1 = full_df[id_cols + v1_features + label_cols].copy()
variant2 = full_df[id_cols + v2_features + label_cols].copy()
variant3 = full_df[id_cols + v3_features + label_cols].copy()

# Full fused dataset retains all 133 dictionary columns + ML targets
full_ordered_cols = ["pump_id", "timestamp"] + [c for c in feature_dictionary_133 if c != "pump_id"] + label_cols
# Remove duplicate timestamp if present
full_ordered_cols = list(dict.fromkeys(full_ordered_cols))
full_dataset = full_df[full_ordered_cols].copy()

maintenance_df = pd.DataFrame(maintenance_rows)

# Save files
full_dataset.to_csv(OUT_DIR / "aquaguard_fused_dataset_full.csv", index=False)
variant1.to_csv(OUT_DIR / "variant1_mechanical_only.csv", index=False)
variant2.to_csv(OUT_DIR / "variant2_mechanical_water_quality.csv", index=False)
variant3.to_csv(OUT_DIR / "variant3_fully_fused.csv", index=False)
maintenance_df.to_csv(OUT_DIR / "maintenance_logs_REFERENCE_ONLY_not_used_in_training.csv", index=False)

print("=" * 80)
print("AQUAGUARD SYNTHETIC DATASET GENERATION SUCCESSFUL")
print("=" * 80)
print(f"Full Dataset (133 columns + targets): {full_dataset.shape}")
print(f"Variant 1 (Mechanical Only):          {variant1.shape} -> {len(v1_features)} features")
print(f"Variant 2 (Mech + Water Quality):     {variant2.shape} -> {len(v2_features)} features")
print(f"Variant 3 (Fully Fused):              {variant3.shape} -> {len(v3_features)} features")
print("\nRows per pump:")
print(full_dataset.groupby("pump_id").size())
print("\nFailure mode distribution:")
print(full_dataset["failure_mode_label"].value_counts())
print("\nSplit distribution per pump:")
print(full_dataset.groupby(["pump_id", "data_split"]).size().unstack(fill_value=0))
