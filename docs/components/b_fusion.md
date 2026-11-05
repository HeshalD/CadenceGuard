# Component B output contract (for Component C)

Pipeline code: `backend/app/components/b_fusion/pipeline/` (see its README). Dashboard API: `backend/app/components/b_fusion/README.md`.

> **Rows with pump_id=test or placeholder_pump_id=true must never be used for training.**

Component B (live mode) writes one InfluxDB point per completed 5-minute bin.
Schema file: `backend/app/components/b_fusion/pipeline/streaming/output_schema.json` (the writer refuses to write if the data does not match it).

| | |
|---|---|
| InfluxDB | 2.x OSS, Flux, org `cadenceguard` (reached through the SSH tunnel, `http://localhost:8087`) |
| Bucket | `fused_features` (env `INFLUX_OUT_BUCKET`) |
| Measurement | `fused_features` |
| Timestamp | the **start** of the 5-minute bin, UTC, second precision: bin `T` covers `[T, T+5min)` |
| Feature version | tag `fv`, currently `v1` (`FEATURE_VERSION` in `backend/app/components/b_fusion/pipeline/streaming/settings_live.py`) |

## Tags (exactly these four, never more)

| Tag | Meaning |
|---|---|
| `site` | e.g. `badulla` (env `SITE_ID`) |
| `pump_id` | pump identifier (env `PUMP_ID`). **`test` is a placeholder.** |
| `data_source` | always `live` |
| `fv` | feature version. Bumped whenever any feature definition changes. |

## Field types

* Every numeric field is a **float** (never integer, so a field's type cannot flip).
* The six availability flags are **bool**.
* No string fields.
* **NaN and inf are never written**: the field is simply absent from that point. A row for which every field would be absent is not written. Treat an absent field as "not available", never as 0.

## Fields

### Availability flags (bool)

| Field | Meaning |
|---|---|
| `wai_available` | `water_aggression_index` could be computed for this bin |
| `psi_available` | `pump_stress_index` could be computed for this bin |
| `baseline_available` | a real baseline (from live data) was loaded and covers the WAI/PSI inputs |
| `calibrated_inputs` | `ph`, `turbidity_ntu` and `tds_ppm` were all present in the bin, each in at least 6 of the ~10 messages, and `cal_rev` (if present) did not change within the bin. Forward-filled values never count. |
| `placeholder_pump_id` | `pump_id` is still the placeholder `test` |
| `weather_available` | the bin's local (Asia/Colombo) day has weather data |

### Sensor values (float)

| Field | Unit | Meaning |
|---|---|---|
| `temperature` | degC | pump temperature (A1 `temp_c`) |
| `vibration` | **g** (not mm/s) | sqrt(accel_x_std² + accel_y_std² + accel_z_std²), computed per message, then averaged |
| `current` | **ADC counts** (not amps) | A1 `current_rms_raw`, uncalibrated |
| `pH` | pH | A2, only when the sensor is calibrated and valid; otherwise absent |
| `turbidity` | NTU | A2 `turbidity_ntu`, only when calibrated and valid; otherwise absent |
| `tds` | ppm | A2 `tds_ppm`, only when calibrated and valid; otherwise absent |
| `conductivity` | – | **never available** (always absent; there is no conductivity sensor) |
| `rainfall_mm`, `temperature_max_c`, `temperature_min_c`, `humidity_mean_pct` | mm/day, degC, degC, % | Open-Meteo daily weather for Badulla, by local day. Absent when `weather_available` is false. Recent days come from the forecast API (model analysis), not a rain gauge. |

Raw counts and millivolts are **never** presented as pH, NTU or ppm.

### Message counts (float)

`n_msgs_mech`, `n_msgs_water`: number of A1 / A2 messages that fell in the bin (10 expected at one message per 30 s). A sensor value is absent unless at least 6 of the bin's messages contained that field.

### Derived features (float, same names as the replay pipeline)

| Group | Fields |
|---|---|
| Rolling mean/std, 1 h (12 bins) | `{c}_roll_mean_1h`, `{c}_roll_std_1h` |
| Rolling mean/std, 6 h (72 bins) | `{c}_roll_mean_6h`, `{c}_roll_std_6h` |
| 1-day lag (288 bins) | `rainfall_mm_lag_1d`, `pH_lag_1d`, `turbidity_lag_1d` |

for `{c}` in `vibration`, `temperature`, `current`, `pH`, `turbidity`, `conductivity` (24 rolling fields). Rolling fields are absent until a full window of bins exists and at least half of it is non-NaN; lag fields are absent until the lagged bin exists. (The replay pipeline uses `min_periods=1`; live mode is stricter.)

| Field | Meaning |
|---|---|
| `water_aggression_index` | mean of the z-scores of pH distance from 7, turbidity and tds against the **real baseline**. Present only when **all** components in the baseline's `wai_components` are present. Uses tds, not conductivity, so it is **not comparable** with the replay-mode WAI. |
| `pump_stress_index` | mean of the z-scores of vibration (g), temperature, current (ADC counts) against the real baseline. Present only when all three are present. |
| `wai_components_used` | number of WAI components present in the bin (0 to 3) |

### Pass-through fields (float)

Every other numeric A1/A2 field is carried under its original name and averaged per bin: `accel_{x,y,z}_*`, `ae_*`, `mic_*`, `current_mean_raw`, `ph_raw`, `ph_mv`, `turbidity_raw`, `turbidity_mv`, `tds_raw`, `tds_mv`, `flow_lpm` (if calibrated), `cal_rev` (if present). **`flow_pulses` is summed** per bin, not averaged. Excluded: `window_s`, `samples`, `*_n`, `seq`, `up_s`, `temp_c`, and the `*_valid` / `*_calibrated` booleans. The set of pass-through fields depends on what the devices publish; the field set can grow over time.

## Which rows to train on

Use only rows with **all** of:

1. `placeholder_pump_id == false`
2. `calibrated_inputs == true`
3. `baseline_available == true`

for one `pump_id` and one `fv`. Never mix feature versions. `python streaming\export_training_set.py` (run from the pipeline folder) applies these filters and prints how many rows each removed. A row whose flag is absent or NaN fails the filter.

Features are only meaningful when their inputs exist; use `wai_available` / `psi_available` to know whether the index fields are present.

## Flux example

```flux
from(bucket: "fused_features")
  |> range(start: 2026-12-01T00:00:00Z, stop: 2026-12-15T00:00:00Z)
  |> filter(fn: (r) => r._measurement == "fused_features")
  |> filter(fn: (r) => r.pump_id == "P1" and r.fv == "v1" and r.data_source == "live")
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> filter(fn: (r) => r.placeholder_pump_id == false and r.calibrated_inputs == true and r.baseline_available == true)
```

Do not `group()` before `pivot()`: the point mixes float and bool fields and Flux rejects that.

## Re-processing and stale fields

Writing the same tags + timestamp again overwrites the fields it contains, but **fields that are omitted on a re-run are NOT removed from an existing point**. A reprocessed window whose NaN pattern differs can therefore leave stale fields from the earlier run. Re-processing after a feature definition change **must bump `FEATURE_VERSION`** (a new `fv` tag value creates a new series, so no stale fields).

Tags must never be added or removed: changing the tag set creates a new series.

## Timing notes

* A2's timestamp is the end of its 30 s window. A1's timestamp is its publish time and its features can be up to 30 s older, so A1 bin assignment is accurate to about ±30 s. A1 features are short snapshots (1–1.5 s each), not continuous 30 s aggregates. All messages are shifted by −30 s before binning.
* A bin is written once both streams' newest message is at or after the bin end, or 120 s after the bin end at the latest (then a silent stream gives absent fields). Bins are not revisited after they are written.
