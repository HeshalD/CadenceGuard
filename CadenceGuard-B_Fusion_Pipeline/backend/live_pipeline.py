"""
live_pipeline.py  --  processing for the live_v2 source (InfluxDB 2, A1/A2 at 30 s).

Pure functions, no I/O. Everything is tz-aware UTC. The replay (v3) code in
pipeline.py is untouched; this module reuses its constants and keeps the same
feature NAMES (39 features) but has live-specific rules:

BIN LABEL: a 5-min bin is labelled by its START: bin T covers [T, T+5min).
TIMESTAMPS: A2's ts is the END of its 30 s window. A1's ts is its PUBLISH time and
  its features can be up to 30 s older, so A1 bin assignment is accurate to about
  +/-30 s. A1 features are short snapshots (1-1.5 s each), not continuous 30 s
  aggregates. Every message is shifted by -30 s so it lands in the bin it measured.
COMPLETENESS: bin [T, E=T+5min) is complete when, for EACH stream, the newest raw
  message timestamp >= E. If now >= E + GRACE_S it is finalized anyway and a silent
  stream gives NaN (one offline node cannot stall the pipeline).
MIN MESSAGES: a column is NaN for a bin unless >= MIN_MSGS_PER_BIN of the bin's
  messages contained that field (flow_pulses is summed, all else averaged).
FFILL: the mapped sensor columns are forward-filled at most FFILL_LIMIT_BINS bins.
ROLLING / LAG: same names and windows as pipeline.py, but NaN until a full window
  of bins exists and at least ROLL_MIN_FRAC of it is non-NaN (pipeline.py uses
  min_periods=1). Lag is NaN until the lagged bin exists.
"""

import json
import math

import numpy as np
import pandas as pd

import field_map as fm
import settings_live as cfg
from pipeline import (BIN, COMMON_FREQ, LAG_COLUMNS, LAG_STEPS, LOOKBACK, ROLLING_COLUMNS,
                      ROLLING_WINDOWS, VALID_RANGES)

SHIFT = pd.Timedelta(seconds=cfg.MSG_CADENCE_S)
GRACE = pd.Timedelta(seconds=cfg.GRACE_S)
LOCAL_TZ = "Asia/Colombo"            # Open-Meteo daily weather is keyed by local calendar day
ROLL_MIN_FRAC = 0.5

VALID_RANGES_LIVE = {**VALID_RANGES, "tds": (0, None)}
WEATHER_COLUMNS = ["rainfall_mm", "temperature_max_c", "temperature_min_c", "humidity_mean_pct"]
WAI_COMPONENTS_DEFAULT = ["pH_dev", "turbidity", "tds"]
PSI_COMPONENTS_DEFAULT = ["vibration", "temperature", "current"]
FLAG_COLUMNS = ["wai_available", "psi_available", "baseline_available", "calibrated_inputs",
                "placeholder_pump_id", "weather_available"]
INDEX_COLUMNS = ["water_aggression_index", "pump_stress_index", "wai_components_used"]


def to_utc(ts):
    ts = pd.Timestamp(ts)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _empty_index():
    return pd.DatetimeIndex([], tz="UTC")


# ------------------------------------------------------------------ cleaning and binning
def clean_ranges(df):
    """Null physically impossible values (same ranges as pipeline.preprocess, plus tds)."""
    df = df.copy()
    for col, (low, high) in VALID_RANGES_LIVE.items():
        if col in df.columns:
            bad = pd.Series(False, index=df.index)
            if low is not None:
                bad |= df[col] < low
            if high is not None:
                bad |= df[col] > high
            df.loc[bad, col] = np.nan
    return df


def bin_messages(mapped, start, end):
    """Messages -> one row per 5-min bin (label = bin start) for bins in [start, end).
    Returns (values, n_msgs, cal_rev_changed). values has a column per input column;
    cells with fewer than MIN_MSGS_PER_BIN contributing messages are NaN."""
    cols = list(mapped.columns)
    empty = (pd.DataFrame(columns=cols, index=_empty_index(), dtype="float64"),
             pd.Series(dtype="float64", index=_empty_index()),
             pd.Series(dtype=bool, index=_empty_index()))
    if mapped.empty or not isinstance(mapped.index, pd.DatetimeIndex):
        return empty
    shifted = mapped.copy()
    shifted.index = shifted.index - SHIFT
    shifted = shifted[(shifted.index >= start) & (shifted.index < end)]
    if shifted.empty:
        return empty

    groups = shifted.groupby(shifted.index.floor(COMMON_FREQ))
    sum_cols = [c for c in cols if fm.aggregation_for(c) == "sum"]
    values = groups.mean()
    if sum_cols:
        values[sum_cols] = groups[sum_cols].sum(min_count=1)
    counts = groups.count()
    values = values.where(counts >= cfg.MIN_MSGS_PER_BIN)
    n_msgs = groups.size().astype("float64")
    if "cal_rev" in cols:
        changed = groups["cal_rev"].nunique() > 1
    else:
        changed = pd.Series(False, index=values.index)
    return values, n_msgs, changed


def bin_frame(mech_raw, water_raw, fetch_start, end, ffill=True):
    """Both streams on one 5-min grid [fetch_start, end). Adds n_msgs_mech/n_msgs_water
    and `_cal_present` (calibrated inputs present BEFORE any forward-fill)."""
    fetch_start, end = to_utc(fetch_start), to_utc(end)
    idx = pd.date_range(fetch_start, end - BIN, freq=COMMON_FREQ)
    mech_raw = pd.DataFrame() if mech_raw is None else mech_raw
    water_raw = pd.DataFrame() if water_raw is None else water_raw

    mech_v, mech_n, _ = bin_messages(clean_ranges(fm.map_mech(mech_raw)), fetch_start, end)
    water_v, water_n, cal_changed = bin_messages(clean_ranges(fm.map_water(water_raw)), fetch_start, end)

    df = pd.concat([mech_v.reindex(idx), water_v.reindex(idx)], axis=1)
    df = df.loc[:, ~df.columns.duplicated()]
    df = df.reindex(columns=fm.MAPPED_COLUMNS + [c for c in df.columns if c not in fm.MAPPED_COLUMNS])
    df["n_msgs_mech"] = mech_n.reindex(idx).fillna(0.0)
    df["n_msgs_water"] = water_n.reindex(idx).fillna(0.0)

    changed = cal_changed.reindex(idx).fillna(False).astype(bool)
    df["_cal_present"] = (df["pH"].notna() & df["turbidity"].notna() & df["tds"].notna() & ~changed)
    if ffill:
        for col in fm.MAPPED_COLUMNS:
            df[col] = df[col].ffill(limit=cfg.FFILL_LIMIT_BINS)
    return df


# ------------------------------------------------------------------ completeness gate
def completed_end(mech_last, water_last, now, grace_s=None):
    """End of the last COMPLETE bin (exclusive), bin-aligned UTC; None if nothing is complete.
    A bin ending at E is complete if both streams' newest message ts >= E, or now >= E + grace."""
    grace = GRACE if grace_s is None else pd.Timedelta(seconds=grace_s)
    now = to_utc(now)
    by_grace = (now - grace).floor(COMMON_FREQ)
    if mech_last is None or water_last is None:
        by_data = None                              # a stream with no data at all: only grace can finalize
    else:
        by_data = min(to_utc(mech_last), to_utc(water_last)).floor(COMMON_FREQ)
    return by_grace if by_data is None else max(by_data, by_grace)


# ------------------------------------------------------------------ weather
def load_weather(path=None):
    """Daily weather CSV (columns as data/badulla_rainfall_1year.csv) -> naive-date index. Empty if absent."""
    path = path or cfg.WEATHER_CSV
    try:
        df = pd.read_csv(path, parse_dates=["date"]).set_index("date")
    except (FileNotFoundError, KeyError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=WEATHER_COLUMNS, index=pd.DatetimeIndex([]))
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    return df[~df.index.duplicated(keep="last")]


def join_weather(idx, weather):
    """Weather for each bin by LOCAL (Asia/Colombo) calendar day. No fill: days not covered are NaN."""
    days = idx.tz_convert(LOCAL_TZ).tz_localize(None).normalize()
    weather = weather if weather is not None else pd.DataFrame()
    out = pd.DataFrame(index=idx)
    for col in WEATHER_COLUMNS:
        if col in weather.columns:
            out[col] = pd.to_numeric(weather[col], errors="coerce").astype("float64").reindex(days).to_numpy()
        else:
            out[col] = np.nan
    return out


# ------------------------------------------------------------------ baseline
def load_baseline_real(path=None):
    """The REAL baseline (data/live/baseline_stats_real.json), or None if missing/unreadable.
    The synthetic data/baseline_stats.json is never used in live mode."""
    path = path or cfg.BASELINE_FILE_REAL
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data.get("stats"), dict) else None
    except (OSError, ValueError):
        return None


def _stats_ok(baseline, keys):
    if baseline is None:
        return False
    for key in keys:
        s = baseline["stats"].get(key)
        if not s or not all(isinstance(s.get(k), (int, float)) and math.isfinite(s[k]) for k in ("mean", "std")):
            return False
        if s["std"] <= 0:
            return False
    return True


def _z(series, stats):
    return (series - stats["mean"]) / stats["std"]


# ------------------------------------------------------------------ features
def add_rolling_and_lags(df):
    n = len(df)
    for col in ROLLING_COLUMNS:
        for label, window in ROLLING_WINDOWS.items():
            r = df[col].rolling(window, min_periods=max(2, math.ceil(window * ROLL_MIN_FRAC)))
            full = pd.Series(np.arange(n) >= window - 1, index=df.index)
            df[f"{col}_roll_mean_{label}"] = r.mean().where(full)
            df[f"{col}_roll_std_{label}"] = r.std().where(full)
    for col in LAG_COLUMNS:
        for label, steps in LAG_STEPS.items():
            df[f"{col}_lag_{label}"] = df[col].shift(steps)
    return df


def add_indices(df, baseline):
    wai_keys = (baseline or {}).get("wai_components") or WAI_COMPONENTS_DEFAULT
    psi_keys = (baseline or {}).get("psi_components") or PSI_COMPONENTS_DEFAULT
    series = {"pH_dev": (df["pH"] - 7.0).abs(), "turbidity": df["turbidity"], "tds": df["tds"],
              "conductivity": df["conductivity"], "vibration": df["vibration"],
              "temperature": df["temperature"], "current": df["current"]}

    def index_of(keys):
        if not _stats_ok(baseline, keys) or any(k not in series for k in keys):
            return pd.Series(np.nan, index=df.index)
        z = pd.concat([_z(series[k], baseline["stats"][k]) for k in keys], axis=1)
        return z.mean(axis=1).where(z.notna().all(axis=1))        # ALL components must be present

    df["water_aggression_index"] = index_of(wai_keys)
    df["pump_stress_index"] = index_of(psi_keys)
    present = pd.concat([series[k].notna() for k in wai_keys if k in series], axis=1)
    df["wai_components_used"] = present.sum(axis=1).astype("float64")
    return df, _stats_ok(baseline, wai_keys) and _stats_ok(baseline, psi_keys)


def process_window(mech_raw, water_raw, weather, start, end, baseline, pump_id=None):
    """Feature rows for the COMPLETED 5-min bins in [start, end), indexed by bin start (UTC).
    mech_raw / water_raw: raw messages (tidy, UTC) from (start - LOOKBACK) to `end`.
    Empty or sparse input never raises; it yields NaN and False flags."""
    start, end = to_utc(start), to_utc(end)
    if end <= start:
        return pd.DataFrame(index=_empty_index())
    fetch_start = (start - LOOKBACK).floor(COMMON_FREQ)
    df = bin_frame(mech_raw, water_raw, fetch_start, end)

    cal_present = df.pop("_cal_present")
    weather_cols = join_weather(df.index, weather)
    df = pd.concat([df, weather_cols], axis=1)

    # column order: mapped sensors, weather, n_msgs, passthrough, then features
    passthrough = [c for c in df.columns
                   if c not in fm.MAPPED_COLUMNS + WEATHER_COLUMNS + ["n_msgs_mech", "n_msgs_water"]]
    df = df[fm.MAPPED_COLUMNS + WEATHER_COLUMNS + ["n_msgs_mech", "n_msgs_water"] + passthrough]

    df = add_rolling_and_lags(df)
    df, baseline_ok = add_indices(df, baseline)

    pump_id = pump_id if pump_id is not None else cfg.get_pump_id()
    df["wai_available"] = df["water_aggression_index"].notna()
    df["psi_available"] = df["pump_stress_index"].notna()
    df["baseline_available"] = bool(baseline_ok)
    df["calibrated_inputs"] = cal_present.astype(bool)
    df["placeholder_pump_id"] = cfg.is_placeholder_pump(pump_id)
    df["weather_available"] = df["rainfall_mm"].notna()
    for col in FLAG_COLUMNS:
        df[col] = df[col].astype(bool)
    for col in df.columns.difference(FLAG_COLUMNS):          # every numeric column is float64, never int
        df[col] = df[col].astype("float64")

    df = df[df.index >= start]
    df.index.name = "timestamp"
    return df
