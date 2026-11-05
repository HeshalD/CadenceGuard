"""
generate_synthetic.py (v2 - matched date range)

Generates synthetic mechanical + water quality data covering the SAME
date range as the real Badulla rainfall data (so all three datasets
actually overlap when fused).

Run fetch_badulla_rainfall.py FIRST so START_DATE/END_DATE below can
be set to match it -- or just edit the dates manually to match what
your rainfall CSV printed (check the "Date range" line it printed).
"""

import pandas as pd
import numpy as np
from datetime import date, timedelta

np.random.seed(42)

# ---- Config: match your rainfall CSV's date range ----
# From your rainfall run: 2025-08-19 to 2026-08-19
START_DATE = "2025-08-19"
END_DATE = "2026-08-19"

# ---- Generate mechanical data (every 10 seconds) ----
timestamps_mech = pd.date_range(START_DATE, END_DATE, freq="10s")
mechanical_df = pd.DataFrame({
    "timestamp": timestamps_mech,
    "pump_id": "pump1",
    "vibration": np.random.normal(2.5, 0.3, len(timestamps_mech)),
    "temperature": np.random.normal(40, 2, len(timestamps_mech)),
    "current": np.random.normal(5.5, 0.4, len(timestamps_mech)),
})

# ---- Generate water quality data (every 5 minutes) ----
timestamps_water = pd.date_range(START_DATE, END_DATE, freq="5min")
water_df = pd.DataFrame({
    "timestamp": timestamps_water,
    "pump_id": "pump1",
    "pH": np.random.normal(7.0, 0.5, len(timestamps_water)),
    "turbidity": np.random.normal(15, 5, len(timestamps_water)),
    "conductivity": np.random.normal(350, 30, len(timestamps_water)),
})

mechanical_df.to_csv("synthetic_mechanical.csv", index=False)
water_df.to_csv("synthetic_waterquality.csv", index=False)

print(f"Generated mechanical data: {len(mechanical_df)} rows, "
      f"{mechanical_df['timestamp'].min()} to {mechanical_df['timestamp'].max()}")
print(f"Generated water quality data: {len(water_df)} rows, "
      f"{water_df['timestamp'].min()} to {water_df['timestamp'].max()}")
print("\nSynthetic data regenerated to match rainfall date range.")