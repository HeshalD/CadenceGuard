"""
generate_synthetic_v4.py
========================
Generates synthetic data that exactly matches the REAL A1 / A2 InfluxDB schema.

  Mechanical (measurement "mech", node="a1")  -- 54 fields, every 30 s
  Water quality (measurement "water", node="a2") -- 20 fields, every 30 s

All field names, units, boolean semantics, and "absent when uncalibrated"
behaviour match what the prompt describes:

  * temp_c                          -- pump temperature (°C)
  * accel_{x|y|z}_{...}            -- 13 statistical features per axis (g)
  * ae_*                            -- acoustic emission (3 band energies + cps + threshold)
  * mic_*                           -- microphone (3 band energies + spectral centroid)
  * current_rms_raw / current_mean_raw  -- RAW ADC counts (NOT amps)

  * window_s, samples               -- window metadata
  * ph_raw, ph_mv, ph_n, ph_valid, ph_calibrated
  * turbidity_raw, turbidity_mv, turbidity_n, turbidity_valid, turbidity_calibrated
  * tds_raw, tds_mv, tds_n, tds_valid, tds_calibrated
  * flow_pulses, flow_valid, flow_calibrated

Key behavioural rules (matching prompt):
  - BOOLEAN fields (ph_valid, ph_calibrated, …) are written as Python bool.
  - Calibrated values (ph, turbidity_ntu, tds_ppm, flow_lpm) are ABSENT
    (column dropped) when uncalibrated -- controlled by CALIBRATED flag below.
  - current_rms_raw / current_mean_raw are ADC counts, never converted to amps.
  - A field is absent (NaN → dropped on write) when sensor fails its valid check.
  - Every 30 s timestamp, UTC, tz-aware DatetimeIndex.
  - Tags written separately: site, pump_id, node, type, topic.

Output CSVs (data/live/):
  synthetic_mech_v4.csv
  synthetic_water_v4.csv

Run:
  python data_prep/generate_synthetic_v4.py [--days N] [--calibrated] [--seed S]
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

import argparse
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
START_DATE    = "2025-08-19"
CADENCE_S     = 30          # seconds between messages (matches A1/A2)
DEFAULT_DAYS  = 14          # 14 days = 40 320 rows per measurement
RAINFALL_CSV  = DATA / "badulla_rainfall_1year.csv"

# When CALIBRATED=True the calibrated value columns appear (ph, turbidity_ntu,
# tds_ppm, flow_lpm, conductivity). For synthetic data, this defaults to True
# so the pipeline has complete, realistic values to train on and compute baselines.
DEFAULT_CALIBRATED = True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rng(seed):
    return np.random.default_rng(seed)


def _timestamps(start: str, n: int) -> pd.DatetimeIndex:
    """UTC tz-aware DatetimeIndex, every CADENCE_S seconds."""
    return pd.date_range(
        pd.Timestamp(start, tz="UTC"),
        periods=n,
        freq=f"{CADENCE_S}s",
    )


def _accel_axis(rng, n: int, base_rms: float, label: str) -> dict:
    """
    Generate all 13 statistical features for one accelerometer axis.

    Fully vectorised: derives all stats analytically from a Gaussian model
    with a small additive harmonic, then perturbs them with realistic noise.
    This matches what the real A1 firmware computes over a 30-s window.

    Units: g (acceleration in multiples of gravitational acceleration).
    """
    # ------------------------------------------------------------------
    # Core statistical moments (analytical formulas for a Gaussian signal
    # plus a sinusoidal component; perturbed by per-window noise).
    # ------------------------------------------------------------------

    # RMS ≈ sqrt(noise_var + harmonic_amplitude²/2) + small sample noise
    harmonic_amp = base_rms * 0.30           # harmonic is 30% of total power
    noise_std    = base_rms * 0.92           # broadband noise std

    rms  = np.sqrt(noise_std**2 + (harmonic_amp**2) / 2) * rng.normal(1, 0.01, n)
    rms  = np.abs(rms)

    std  = rms * rng.normal(1.0, 0.008, n)   # std ≈ rms for zero-mean
    std  = np.abs(std)

    mean = rng.normal(0.0, noise_std * 0.005, n)   # near-zero mean (sensor bias)

    variance = std**2

    # Skewness: near 0 for Gaussian; small random perturbations
    skewness = rng.normal(0.0, 0.08, n)

    # Kurtosis: 3 for Gaussian + harmonic lifts it slightly
    kurtosis = rng.normal(2.95 + 0.12 * (harmonic_amp / base_rms), 0.15, n)

    # SS and RSS (for a 30 s window at ~1 kHz → ~30 000 samples)
    SAMPLES = 30_000
    ss  = variance * SAMPLES                          # sum of squares
    rss = np.sqrt(ss)                                 # root sum of squares

    # Shape factor = RMS / mean(|x|)  ≈ sqrt(π/2) ≈ 1.2533 for Gaussian
    shape_factor = rng.normal(1.2533, 0.04, n)

    # Crest factor = max(|x|) / RMS  (typically 3-5 for a lightly loaded pump)
    crest_factor = rng.normal(3.5, 0.4, n).clip(2.5, 6.0)

    # Impulse factor = max(|x|) / mean(|x|)
    impulse_factor = crest_factor * shape_factor

    # ------------------------------------------------------------------
    # Band energies (proportional to total power; split by frequency band)
    # A1 uses: low <10 Hz, mid 10-500 Hz, high >500 Hz (out of ~1 kHz BW)
    # ------------------------------------------------------------------
    total_energy = ss.copy()
    # Harmonics mostly fall in the mid band; low band is small for pump vib.
    frac_low  = rng.uniform(0.02, 0.08, n)
    frac_high = rng.uniform(0.05, 0.15, n)
    frac_mid  = 1.0 - frac_low - frac_high

    band_low_energy  = total_energy * frac_low
    band_mid_energy  = total_energy * frac_mid
    band_high_energy = total_energy * frac_high

    return {
        f"accel_{label}_mean":          mean,
        f"accel_{label}_variance":      variance,
        f"accel_{label}_std":           std,
        f"accel_{label}_skewness":      skewness,
        f"accel_{label}_kurtosis":      kurtosis,
        f"accel_{label}_rms":           rms,
        f"accel_{label}_rss":           rss,
        f"accel_{label}_ss":            ss,
        f"accel_{label}_shape_factor":  shape_factor,
        f"accel_{label}_impulse_factor":impulse_factor,
        f"accel_{label}_crest_factor":  crest_factor,
        f"accel_{label}_band_low_energy":  band_low_energy,
        f"accel_{label}_band_mid_energy":  band_mid_energy,
        f"accel_{label}_band_high_energy": band_high_energy,
    }


# ---------------------------------------------------------------------------
# Mechanical (mech / A1)
# ---------------------------------------------------------------------------

def generate_mech(n: int, start: str, rng, pump_id: str, site: str) -> pd.DataFrame:
    """
    54 numeric fields + tag columns.
    Timestamps: UTC tz-aware, every 30 s.
    """
    print(f"  Generating mech: {n} rows …", flush=True)
    idx = _timestamps(start, n)

    # ----- temperature -----
    temp_c = rng.normal(40.0, 1.2, n).clip(25, 85)

    # ----- accelerometer axes -----
    # base RMS in g: x≈0.5, y≈0.6, z≈1.0 (gravity bias handled by mean)
    accel_x = _accel_axis(rng, n, base_rms=0.50, label="x")
    accel_y = _accel_axis(rng, n, base_rms=0.60, label="y")
    accel_z = _accel_axis(rng, n, base_rms=1.00, label="z")

    # ----- acoustic emission -----
    ae_cps           = rng.uniform(500, 5000, n)      # counts per second
    ae_threshold_used= rng.uniform(0.1, 0.5, n)       # threshold voltage
    ae_band_low      = rng.uniform(1e4, 1e5, n)       # energy, AU
    ae_band_mid      = rng.uniform(5e4, 5e5, n)
    ae_band_high     = rng.uniform(1e3, 1e4, n)

    # ----- microphone -----
    mic_band_low     = rng.uniform(1e3, 1e4, n)
    mic_band_mid     = rng.uniform(5e3, 5e4, n)
    mic_band_high    = rng.uniform(1e2, 1e3, n)
    mic_spectral_centroid_hz = rng.uniform(800, 3500, n)

    # ----- current: RAW ADC COUNTS, NOT amps -----
    # A typical 12-bit ADC at 3.3V ref → counts 0-4095.
    # A CT sensor biased at mid-rail might read ~2000 counts at idle.
    current_rms_raw  = rng.normal(2048, 80, n).clip(1000, 3500)
    current_mean_raw = rng.normal(2040, 15, n).clip(1000, 3500)

    # Build DataFrame
    cols = {"temp_c": temp_c}
    cols.update(accel_x)
    cols.update(accel_y)
    cols.update(accel_z)
    cols.update({
        "ae_cps":            ae_cps,
        "ae_threshold_used": ae_threshold_used,
        "ae_band_low":       ae_band_low,
        "ae_band_mid":       ae_band_mid,
        "ae_band_high":      ae_band_high,
        "mic_band_low":      mic_band_low,
        "mic_band_mid":      mic_band_mid,
        "mic_band_high":     mic_band_high,
        "mic_spectral_centroid_hz": mic_spectral_centroid_hz,
        "current_rms_raw":   current_rms_raw,
        "current_mean_raw":  current_mean_raw,
    })

    df = pd.DataFrame(cols, index=idx)
    df.index.name = "timestamp"

    # Tag columns (written as metadata; not float fields)
    df["site"]    = site
    df["pump_id"] = pump_id
    df["node"]    = "a1"
    df["type"]    = "mech"
    df["topic"]   = f"cadenceguard/{site}/{pump_id}/a1/mech"

    return df


# ---------------------------------------------------------------------------
# Water quality (water / A2)
# ---------------------------------------------------------------------------

def generate_water(
    n: int, start: str, rng,
    pump_id: str, site: str,
    calibrated: bool,
    rainfall_csv: Path | None = None,
) -> pd.DataFrame:
    """
    20 base fields (all sensors uncalibrated → no ph/turbidity_ntu/tds_ppm/flow_lpm).
    If calibrated=True, the four calibrated value columns are added.
    Booleans are written as Python bool (True/False).
    """
    print(f"  Generating water quality: {n} rows (calibrated={calibrated}) …", flush=True)
    idx = _timestamps(start, n)

    window_s = np.full(n, 30.0)
    samples  = rng.integers(28, 33, n).astype(float)   # ~30 samples per 30 s

    # ---- rainfall effect on turbidity (optional realism) ----
    rain_effect = np.zeros(n)
    if rainfall_csv and rainfall_csv.exists():
        try:
            rain = pd.read_csv(rainfall_csv, parse_dates=["date"]).set_index("date")
            rain_5min = rain["rainfall_mm"].resample("30s").ffill()
            rain_effect_ser = rain_5min.shift(72).ewm(span=2160, adjust=False).mean()
            rain_effect_ser = rain_effect_ser.reindex(idx.tz_localize(None), method="nearest").fillna(0)
            rain_effect = rain_effect_ser.values
        except Exception as e:
            print(f"    [warn] Could not load rainfall for rain effect: {e}")

    # ---- pH ----
    ph_raw   = rng.uniform(1800, 2200, n)          # ADC counts
    ph_mv    = (ph_raw / 4095) * 3300              # mV  (12-bit @ 3.3 V)
    ph_n     = samples.copy()
    ph_valid = rng.random(n) > 0.02               # 98% valid

    # ---- turbidity ----
    turbidity_base  = np.clip(rng.normal(15, 5, n) + rain_effect * 0.8, 0, None)
    turbidity_raw   = rng.uniform(400, 800, n) + rain_effect * 5
    turbidity_mv    = (turbidity_raw / 4095) * 3300
    turbidity_n     = samples.copy()
    turbidity_valid = rng.random(n) > 0.02

    # ---- TDS ----
    tds_base  = np.clip(rng.normal(350, 30, n), 0, None)
    tds_raw   = rng.uniform(1500, 2500, n)
    tds_mv    = (tds_raw / 4095) * 3300
    tds_n     = samples.copy()
    tds_valid = rng.random(n) > 0.02

    # ---- flow ----
    flow_pulses    = rng.integers(40, 60, n).astype(float)
    flow_valid     = rng.random(n) > 0.03

    # -- boolean calibrated flags (all False while uncalibrated) --
    ph_calibrated        = np.zeros(n, dtype=bool)
    turbidity_calibrated = np.zeros(n, dtype=bool)
    tds_calibrated       = np.zeros(n, dtype=bool)
    flow_calibrated      = np.zeros(n, dtype=bool)

    df = pd.DataFrame({
        "window_s":            window_s,
        "samples":             samples,
        # ph
        "ph_raw":              ph_raw,
        "ph_mv":               ph_mv,
        "ph_n":                ph_n,
        "ph_valid":            ph_valid,
        "ph_calibrated":       ph_calibrated,
        # turbidity
        "turbidity_raw":       turbidity_raw,
        "turbidity_mv":        turbidity_mv,
        "turbidity_n":         turbidity_n,
        "turbidity_valid":     turbidity_valid,
        "turbidity_calibrated":turbidity_calibrated,
        # tds
        "tds_raw":             tds_raw,
        "tds_mv":              tds_mv,
        "tds_n":               tds_n,
        "tds_valid":           tds_valid,
        "tds_calibrated":      tds_calibrated,
        # flow
        "flow_pulses":         flow_pulses,
        "flow_valid":          flow_valid,
        "flow_calibrated":     flow_calibrated,
    }, index=idx)

    # Apply valid masks: invalid rows → NaN on the raw/mv/n fields
    for sensor, valid_col in [
        ("ph",        "ph_valid"),
        ("turbidity", "turbidity_valid"),
        ("tds",       "tds_valid"),
    ]:
        mask = ~df[valid_col]
        for col in [f"{sensor}_raw", f"{sensor}_mv", f"{sensor}_n"]:
            df.loc[mask, col] = np.nan
    df.loc[~df["flow_valid"], "flow_pulses"] = np.nan

    # ---- Calibrated values (provided for realistic synthetic pipeline) ----
    if calibrated:
        df["ph_calibrated"]        = True
        df["turbidity_calibrated"] = True
        df["tds_calibrated"]       = True
        df["flow_calibrated"]      = True

        # Realistic calibrated water values:
        df["ph"] = np.clip(rng.normal(7.1, 0.35, n), 6.0, 8.5)
        df["turbidity_ntu"] = turbidity_base
        df["tds_ppm"] = tds_base
        # Standard conversion: electrical conductivity (uS/cm) ≈ TDS (ppm) / 0.65
        df["conductivity"] = tds_base / 0.65

        K_FACTOR = 450.0
        df["flow_lpm"] = (df["flow_pulses"] / K_FACTOR) * (60.0 / 30.0)

    df.index.name = "timestamp"

    # Tag columns
    df["site"]    = site
    df["pump_id"] = pump_id
    df["node"]    = "a2"
    df["type"]    = "water"
    df["topic"]   = f"cadenceguard/{site}/{pump_id}/a2/water"

    return df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Generate synthetic A1/A2 data matching the real InfluxDB schema."
    )
    parser.add_argument("--days",       type=int,  default=DEFAULT_DAYS,
                        help=f"Number of days to generate (default {DEFAULT_DAYS})")
    parser.add_argument("--start",      default=START_DATE,
                        help=f"Start date UTC (default {START_DATE})")
    parser.add_argument("--pump-id",    default="test",
                        help="pump_id tag (default 'test')")
    parser.add_argument("--site",       default="badulla",
                        help="site tag (default 'badulla')")
    parser.add_argument("--calibrated", action="store_true",
                        default=DEFAULT_CALIBRATED,
                        help="Include calibrated sensor values (ph, turbidity_ntu, tds_ppm, flow_lpm)")
    parser.add_argument("--seed",       type=int, default=42,
                        help="Random seed (default 42)")
    parser.add_argument("--out-dir",    default=None,
                        help="Output directory (default: data/live/)")
    args = parser.parse_args()

    rng = _rng(args.seed)
    n   = int(args.days * 24 * 3600 / CADENCE_S)  # rows per measurement

    out_dir = Path(args.out_dir) if args.out_dir else DATA / "live"
    out_dir.mkdir(parents=True, exist_ok=True)

    mech_out  = out_dir / "synthetic_mech_v4.csv"
    water_out = out_dir / "synthetic_water_v4.csv"

    print(f"\nGenerating {args.days} days of data ({n} rows each, every {CADENCE_S}s)")
    print(f"  Start : {args.start} UTC")
    print(f"  pump_id: {args.pump_id}  site: {args.site}")
    print(f"  calibrated: {args.calibrated}  seed: {args.seed}")
    print(f"  Output: {out_dir}\n")

    # ---- Mech ----
    mech_df = generate_mech(n, args.start, rng, args.pump_id, args.site)
    mech_df.to_csv(mech_out)
    print(f"\n  OK Mech saved : {mech_out}  ({len(mech_df)} rows, {len(mech_df.columns)} columns)")

    # ---- Water quality ----
    water_df = generate_water(
        n, args.start, rng,
        args.pump_id, args.site,
        calibrated=args.calibrated,
        rainfall_csv=RAINFALL_CSV,
    )
    water_df.to_csv(water_out)
    print(f"  OK Water saved: {water_out}  ({len(water_df)} rows, {len(water_df.columns)} columns)")

    # ---- Field summary ----
    mech_fields  = [c for c in mech_df.columns  if c not in ("site","pump_id","node","type","topic")]
    water_fields = [c for c in water_df.columns if c not in ("site","pump_id","node","type","topic")]

    print(f"\n{'='*60}")
    print(f"Mech fields  ({len(mech_fields)}): {', '.join(mech_fields)}")
    print(f"\nWater fields ({len(water_fields)}): {', '.join(water_fields)}")

    print(f"\n{'='*60}")
    print("Quick stats — mech:")
    print(mech_df[["temp_c","accel_x_rms","accel_z_rms",
                    "current_rms_raw","ae_cps"]].describe().round(3))
    print("\nQuick stats — water:")
    wq_show = ["ph_raw","ph_mv","turbidity_raw","tds_raw","flow_pulses"]
    if args.calibrated:
        wq_show += ["ph","turbidity_ntu","tds_ppm","flow_lpm"]
    print(water_df[wq_show].describe().round(3))

    print(f"\nDone.  Run with --calibrated to also generate ph/turbidity_ntu/tds_ppm/flow_lpm columns.")


if __name__ == "__main__":
    main()
