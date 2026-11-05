"""
field_map.py  --  the ONE place that maps raw A1/A2 fields to pipeline columns.

Mapping (per 30 s message, before resampling):
  temperature  <- mech.temp_c                                        degC
  vibration    <- sqrt(accel_x_std^2 + accel_y_std^2 + accel_z_std^2)   g (NOT mm/s)
                  (same definition A1 uses for its own diagnostics; NaN if any axis is absent)
  current      <- mech.current_rms_raw                               adc_counts (NOT amps)
  pH           <- water.ph              (exists only when calibrated + valid, else NaN)
  turbidity    <- water.turbidity_ntu   (idem)
  tds          <- water.tds_ppm         (idem)
  conductivity <- not available: all-NaN column kept so existing code still runs

A mapped water value is NaN when its <sensor>_valid or <sensor>_calibrated flag is false.
Raw counts / mV are NEVER used as pH / NTU / ppm.

PASSTHROUGH: every other numeric field is carried under its original name, except
bookkeeping fields (window_s, samples, *_n, seq, up_s), the redundant temp_c and the
fields consumed by a mapping above (ph, turbidity_ntu, tds_ppm, current_rms_raw).
<sensor>_raw / <sensor>_mv are kept. *_valid / *_calibrated booleans are used for
masking and not carried. flow_pulses is SUMMED per 5-min bin; all others are averaged.
"""

import numpy as np
import pandas as pd

import settings_live as cfg

UNITS = {
    "temperature": "degC",
    "vibration": "g",
    "current": "adc_counts",
    "pH": "pH",
    "turbidity": "NTU",
    "tds": "ppm",
    "conductivity": None,
}

MAPPED_COLUMNS = ["temperature", "vibration", "current", "pH", "turbidity", "tds", "conductivity"]
ACCEL_STD_FIELDS = ["accel_x_std", "accel_y_std", "accel_z_std"]

# water sensor -> (source field, mapped column)
WATER_SENSORS = {"ph": ("ph", "pH"),
                 "turbidity": ("turbidity_ntu", "turbidity"),
                 "tds": ("tds_ppm", "tds")}

EXCLUDE_EXACT = {"window_s", "samples", "seq", "up_s", "temp_c"}
EXCLUDE_SUFFIXES = ("_n",)
FLAG_SUFFIXES = ("_valid", "_calibrated")
CONSUMED = {"ph", "turbidity_ntu", "tds_ppm", "current_rms_raw"}
SUM_FIELDS = {"flow_pulses"}


def aggregation_for(column):
    """How a column is combined within a 5-min bin."""
    return "sum" if column in SUM_FIELDS else "mean"


def _num(df, col):
    if col not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce").astype("float64")


def _is_false(df, col):
    """True where a boolean flag is explicitly False (absent / NaN flag is not False)."""
    if col not in df.columns:
        return pd.Series(False, index=df.index)
    return df[col].map(lambda v: isinstance(v, (bool, np.bool_)) and not v).astype(bool)


def _is_bool_like(series):
    if pd.api.types.is_bool_dtype(series):
        return True
    vals = series.dropna()
    return len(vals) > 0 and vals.map(lambda v: isinstance(v, (bool, np.bool_))).all()


def _passthrough(df, mapped):
    out = {}
    for col in df.columns:
        if (col in EXCLUDE_EXACT or col in CONSUMED or col in mapped
                or col.endswith(EXCLUDE_SUFFIXES) or col.endswith(FLAG_SUFFIXES)
                or _is_bool_like(df[col])):
            continue
        values = pd.to_numeric(df[col], errors="coerce").astype("float64")
        if values.notna().sum() == 0 and df[col].notna().sum() > 0:
            continue                       # non-numeric (string) field
        out[col] = values
    return pd.DataFrame(out, index=df.index)


def map_mech(df, passthrough=None):
    """A1 messages (tidy DataFrame, UTC index) -> mapped + passthrough columns."""
    passthrough = cfg.PASSTHROUGH if passthrough is None else passthrough
    out = pd.DataFrame(index=df.index)
    out["temperature"] = _num(df, "temp_c")
    squares = sum(_num(df, f) ** 2 for f in ACCEL_STD_FIELDS)   # NaN if any axis is absent
    out["vibration"] = np.sqrt(squares)
    out["current"] = _num(df, "current_rms_raw")
    if passthrough:
        extra = _passthrough(df, set(out.columns))
        out = pd.concat([out, extra], axis=1)
    return out


def map_water(df, passthrough=None):
    """A2 messages -> pH / turbidity / tds (NaN unless calibrated and valid), conductivity (NaN)."""
    passthrough = cfg.PASSTHROUGH if passthrough is None else passthrough
    out = pd.DataFrame(index=df.index)
    for sensor, (source, target) in WATER_SENSORS.items():
        values = _num(df, source)
        bad = _is_false(df, f"{sensor}_valid") | _is_false(df, f"{sensor}_calibrated")
        out[target] = values.mask(bad)
    out["conductivity"] = np.nan
    if passthrough:
        extra = _passthrough(df, set(out.columns))
        if "flow_lpm" in extra.columns:
            bad = _is_false(df, "flow_valid") | _is_false(df, "flow_calibrated")
            extra["flow_lpm"] = extra["flow_lpm"].mask(bad)
        out = pd.concat([out, extra], axis=1)
    return out
