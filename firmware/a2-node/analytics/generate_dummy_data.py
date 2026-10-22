
from pathlib import Path

import numpy as np
import pandas as pd

# Reproducible synthetic data for software testing only.
rng = np.random.default_rng(42)

N = 7 * 24 * 12  # Seven days, five-minute intervals
timestamps = pd.date_range(
    start="2026-01-01 00:00:00",
    periods=N,
    freq="5min",
    tz="UTC",
)

# Synthetic rainfall events (mm per 5-minute interval).
rainfall = np.zeros(N)
rain_event_starts = [180, 520, 1050, 1450]

for start in rain_event_starts:
    length = 12
    end = min(start + length, N)
    rainfall[start:end] = rng.gamma(
        shape=1.8,
        scale=1.5,
        size=end - start,
    )

# Simulated water-quality readings.
ph = 7.2 + rng.normal(0, 0.04, N)
tds = 320 + rng.normal(0, 5, N)
flow = 10 + rng.normal(0, 0.25, N)
turbidity = 12 + rng.normal(0, 1.0, N)

# Synthetic rainfall context:
# rainfall is followed by a delayed turbidity increase.
for lag in range(1, 7):
    delayed_rain = np.roll(rainfall, lag)
    delayed_rain[:lag] = 0
    turbidity += delayed_rain * 0.8 / lag

# Inject a few artificial events for testing.
# These labels are for evaluation only, not model training.
injected_anomaly = np.zeros(N, dtype=bool)

for start, end in [(400, 406), (1000, 1006), (1600, 1605)]:
    end = min(end, N)
    injected_anomaly[start:end] = True

turbidity[injected_anomaly] += 25
tds[injected_anomaly] += 35

# Example dataset. Values are synthetic, not field measurements.
df = pd.DataFrame({
    "timestamp": timestamps,
    "ph": ph,
    "turbidity_ntu": turbidity,
    "tds_ppm": tds,
    "flow_lpm": flow,
    "rainfall_mm": rainfall,
    "injected_anomaly": injected_anomaly,
    "data_source": "SYNTHETIC_TEST_ONLY",
})

# Store data separately from firmware.
output_dir = Path(__file__).resolve().parent.parent / "data"
output_dir.mkdir(parents=True, exist_ok=True)

output_file = output_dir / "synthetic_sensor_data.csv"
df.to_csv(output_file, index=False)

print("Synthetic dataset created successfully.")
print(f"Rows: {len(df)}")
print(f"Output: {output_file}")
print("\nFirst five rows:")
print(df.head().to_string(index=False))
print("\nInjected test anomalies:", int(injected_anomaly.sum()))
