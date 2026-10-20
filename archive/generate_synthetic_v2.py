"""
generate_synthetic_v3.py (weather-conditioned water quality)

Builds on v2: mechanical data generation is unchanged. Water quality
generation is now CONDITIONED ON RAINFALL, so turbidity and conductivity
respond to real rain events with a lag -- giving causal analysis
(Granger causality, cross-correlation) a real signal to detect later.

Logic:
  - Load the real Badulla rainfall CSV (must be generated first via
    fetch_badulla_rainfall.py)
  - Upsample rainfall to 5-minute resolution (forward-fill, since it's
    daily data)
  - Apply a LAGGED, DECAYING effect: heavy rain today raises turbidity
    and conductivity over the following ~1-2 days, then fades
  - Add this effect on top of the original baseline + noise

Output: synthetic_waterquality.csv (overwrites the old unconditioned version)
        synthetic_mechanical.csv (unchanged, same as v2)
"""

import pandas as pd
import numpy as np

np.random.seed(42)

RAINFALL_CSV = "badulla_rainfall_1year.csv"

# ---- Config ----
START_DATE = "2025-08-19"
END_DATE = "2026-08-19"

# How strongly rainfall affects turbidity/conductivity, and how long the
# effect takes to fade (in hours). These are reasonable starting
# assumptions -- adjust later if you find real-world reference values.
TURBIDITY_RAIN_SENSITIVITY = 0.8     # NTU increase per mm of rain (scaled by decay)
CONDUCTIVITY_RAIN_SENSITIVITY = 0.3  # uS/cm increase per mm of rain (scaled by decay)
EFFECT_LAG_HOURS = 6                 # time before rain starts affecting readings
EFFECT_DECAY_HOURS = 36              # time for the effect to mostly fade out


def generate_mechanical_data():
    timestamps = pd.date_range(START_DATE, END_DATE, freq="10s")
    return pd.DataFrame({
        "timestamp": timestamps,
        "pump_id": "pump1",
        "vibration": np.random.normal(2.5, 0.3, len(timestamps)),
        "temperature": np.random.normal(40, 2, len(timestamps)),
        "current": np.random.normal(5.5, 0.4, len(timestamps)),
    })


def load_rainfall_at_5min():
    rainfall = pd.read_csv(RAINFALL_CSV)
    rainfall["date"] = pd.to_datetime(rainfall["date"])
    rainfall = rainfall.set_index("date").sort_index()

    # Upsample daily rainfall to 5-minute resolution (forward-fill the
    # daily total across that day -- a simplification, but good enough
    # for building a realistic lagged response)
    rainfall_5min = rainfall["rainfall_mm"].resample("5min").ffill()
    return rainfall_5min


def compute_rain_effect(rainfall_5min, timestamps):
    """
    Builds a lagged, decaying 'rain effect' signal: each rain event
    raises the effect value, which then decays exponentially over
    EFFECT_DECAY_HOURS, shifted forward by EFFECT_LAG_HOURS.
    """
    # Shift rainfall forward in time by the lag (effect appears later)
    lag_steps = int((EFFECT_LAG_HOURS * 60) / 5)  # 5-min steps
    rain_shifted = rainfall_5min.shift(lag_steps).fillna(0)

    # Apply exponential decay via an EWM (exponentially weighted mean)
    # acting like a decaying "memory" of recent rain
    decay_steps = int((EFFECT_DECAY_HOURS * 60) / 5)
    rain_effect = rain_shifted.ewm(span=decay_steps, adjust=False).mean()

    # Align to the water quality timestamps
    rain_effect = rain_effect.reindex(timestamps, method="nearest")
    return rain_effect


def generate_water_quality_data():
    timestamps = pd.date_range(START_DATE, END_DATE, freq="5min")

    rainfall_5min = load_rainfall_at_5min()
    rain_effect = compute_rain_effect(rainfall_5min, timestamps)

    # Baseline + noise (same as v2) + rainfall-driven effect
    turbidity = (
        np.random.normal(15, 5, len(timestamps))
        + rain_effect.values * TURBIDITY_RAIN_SENSITIVITY
    )
    conductivity = (
        np.random.normal(350, 30, len(timestamps))
        + rain_effect.values * CONDUCTIVITY_RAIN_SENSITIVITY
    )
    # pH stays independent of rainfall for now (could be added later)
    pH = np.random.normal(7.0, 0.5, len(timestamps))

    return pd.DataFrame({
        "timestamp": timestamps,
        "pump_id": "pump1",
        "pH": pH,
        "turbidity": turbidity,
        "conductivity": conductivity,
    })


def main():
    mechanical_df = generate_mechanical_data()
    water_df = generate_water_quality_data()

    mechanical_df.to_csv("synthetic_mechanical.csv", index=False)
    water_df.to_csv("synthetic_waterquality.csv", index=False)

    print(f"Mechanical data: {len(mechanical_df)} rows")
    print(f"Water quality data: {len(water_df)} rows (now rainfall-conditioned)")
    print(f"\nTurbidity stats:\n{water_df['turbidity'].describe()}")
    print(f"\nConductivity stats:\n{water_df['conductivity'].describe()}")
    print("\nSynthetic data regenerated with weather-conditioned water quality.")


if __name__ == "__main__":
    main()