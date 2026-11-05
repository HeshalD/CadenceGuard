"""
influx_v2_writer.py  --  the ONLY module that writes to InfluxDB 2.x.

Writes pipeline output to INFLUX_OUT_BUCKET (default "fused_features"), measurement
"fused_features", using the write token INFLUX_WRITE_TOKEN. Before EVERY write the
target bucket is asserted: it must equal INFLUX_OUT_BUCKET and must not be the raw
bucket INFLUX_BUCKET or the literal "pumps". The reader (influx_v2_io.py) uses a
separate client and token and has no write code.

Schema (see docs/components/b_fusion.md at the repo root):
  tags   : site, pump_id, data_source ("live"), fv (FEATURE_VERSION)  -- exactly these four
  fields : every numeric feature as FLOAT (never int); the six availability flags as BOOL;
           no strings. NaN / inf are never written (field omitted; empty row skipped).
  time   : the 5-min bin START, tz-aware UTC, second precision.

Re-writing the same tags + timestamp overwrites matching fields, but fields OMITTED on a
re-run are NOT removed from an existing point (stale-field caveat).
"""

import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
from influxdb_client import Point, WritePrecision

import settings_live as cfg

SCHEMA_FILE = Path(__file__).resolve().parent / "output_schema.json"
TAG_KEYS = ("site", "pump_id", "data_source", "fv")
MAX_BATCH = 5000
RETRIES = 5                     # attempts per batch
BACKOFF_BASE_S = 1.0            # waits 1, 2, 4, 8 s between attempts
RAW_BUCKET_NAME = "pumps"       # hard guard, independent of env

# Not counted when deciding whether a row carries any data: counters that are always finite
# and the external daily weather. A row with no other finite float is NOT written to InfluxDB
# (it stays in the local CSV).
NON_DATA_FIELDS = {"n_msgs_mech", "n_msgs_water", "wai_components_used",
                   "rainfall_mm", "temperature_max_c", "temperature_min_c", "humidity_mean_pct",
                   "rainfall_mm_lag_1d"}          # weather-derived: finite even when both devices are silent


class ForbiddenBucket(RuntimeError):
    pass


class SchemaMismatch(RuntimeError):
    pass


class WriteFailed(RuntimeError):
    pass


# ------------------------------------------------------------------ bucket guard
def assert_target_bucket(bucket):
    """Raise unless `bucket` is exactly INFLUX_OUT_BUCKET and is not the raw bucket."""
    raw, out = cfg.get_bucket(), cfg.get_out_bucket()
    if bucket == RAW_BUCKET_NAME or bucket == raw:
        raise ForbiddenBucket(f"Refusing to write to raw bucket {bucket!r}. Nothing may ever write there.")
    if out == RAW_BUCKET_NAME or out == raw:
        raise ForbiddenBucket("INFLUX_OUT_BUCKET is the same as the raw bucket. Refusing to write.")
    if bucket != out:
        raise ForbiddenBucket(f"Refusing to write to bucket {bucket!r}: only INFLUX_OUT_BUCKET ({out!r}) is allowed.")


# ------------------------------------------------------------------ schema
def load_schema(path=None):
    with open(path or SCHEMA_FILE) as f:
        schema = json.load(f)
    if tuple(schema["tags"]) != TAG_KEYS:
        raise SchemaMismatch(f"output_schema.json tags {schema['tags']} != {list(TAG_KEYS)}")
    return schema


def expected_type(schema, column):
    return schema["fields"].get(column, schema.get("passthrough_default", "float"))


def verify_columns(df, schema=None):
    """Refuse (SchemaMismatch) if any column's dtype disagrees with output_schema.json."""
    schema = schema or load_schema()
    problems = []
    for col in df.columns:
        if col in TAG_KEYS:
            problems.append(f"{col}: tags are set by the writer, not columns")
            continue
        want, s = expected_type(schema, col), df[col]
        if want == "bool":
            ok = pd.api.types.is_bool_dtype(s)
        else:
            ok = pd.api.types.is_float_dtype(s) and not pd.api.types.is_bool_dtype(s)
        if not ok:
            problems.append(f"{col}: expected {want}, got {s.dtype}")
    if problems:
        raise SchemaMismatch("DataFrame does not match output_schema.json: " + "; ".join(problems[:10]))


def no_data_mask(df, schema=None):
    """True for rows in which every numeric feature is NaN/inf (only flags, counters and weather left)."""
    schema = schema or load_schema()
    cols = [c for c in df.columns if expected_type(schema, c) != "bool" and c not in NON_DATA_FIELDS]
    if not cols:
        return pd.Series(True, index=df.index)
    values = df[cols].astype("float64").to_numpy()
    return pd.Series(~np.isfinite(values).any(axis=1), index=df.index)


# ------------------------------------------------------------------ points
def build_points(df, site, pump_id, fv=None, data_source=None, schema=None, stats=None):
    """DataFrame (tz-aware UTC DatetimeIndex = bin start) -> list of Points. Verifies the schema first.
    Rows with no numeric data (see no_data_mask) are skipped; their number is added to
    stats["no_data_rows"] if a dict is passed."""
    schema = schema or load_schema()
    verify_columns(df, schema)
    if stats is not None:
        stats.setdefault("no_data_rows", 0)
    if df.empty:
        return []
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise SchemaMismatch("Index must be a tz-aware UTC DatetimeIndex.")
    fv = fv if fv is not None else cfg.FEATURE_VERSION
    data_source = data_source if data_source is not None else cfg.DATA_SOURCE_TAG
    index = df.index.tz_convert("UTC")
    bool_cols = [c for c in df.columns if expected_type(schema, c) == "bool"]

    empty_rows = no_data_mask(df, schema).to_numpy()
    points = []
    for ts, row, is_empty in zip(index, df.to_dict("records"), empty_rows):
        if is_empty:
            if stats is not None:
                stats["no_data_rows"] += 1
            continue
        fields = {}
        for col, value in row.items():
            if value is None or value is pd.NA:
                continue
            if col in bool_cols:
                fields[col] = bool(value)
            else:
                number = float(value)                # never int
                if math.isfinite(number):            # NaN / inf are omitted
                    fields[col] = number
        if not fields:
            continue
        p = Point(cfg.OUT_MEASUREMENT)
        for key, val in zip(TAG_KEYS, (site, pump_id, data_source, fv)):
            p = p.tag(key, str(val))
        for col, value in fields.items():
            p = p.field(col, value)
        points.append(p.time(ts.to_pydatetime(), WritePrecision.S))
    return points


def batches(points, size=MAX_BATCH):
    for i in range(0, len(points), size):
        yield points[i:i + size]


# ------------------------------------------------------------------ writing
def get_write_client():
    """Write client (INFLUX_WRITE_TOKEN). Separate from the reader's client."""
    cfg.require_token(cfg.TOKEN_WRITE, "read+write token for the output bucket")
    from influxdb_client import InfluxDBClient
    return InfluxDBClient(url=cfg.get_url(), token=cfg._token_value(cfg.TOKEN_WRITE),
                          org=cfg.get_org(), timeout=cfg.HTTP_TIMEOUT_MS)


class Writer:
    def __init__(self, client=None, sleep=time.sleep):
        self.client = client or get_write_client()
        self.sleep = sleep
        self._api = None

    @property
    def bucket(self):
        return cfg.get_out_bucket()

    def _write_api(self):
        if self._api is None:
            from influxdb_client.client.write_api import SYNCHRONOUS
            self._api = self.client.write_api(write_options=SYNCHRONOUS)
        return self._api

    def _write_batch(self, batch, bucket):
        """One synchronous write with retries. The bucket is asserted before EVERY attempt."""
        last = None
        for attempt in range(RETRIES):
            assert_target_bucket(bucket)
            try:
                self._write_api().write(bucket=bucket, org=cfg.get_org(), record=batch)
                return
            except ForbiddenBucket:
                raise
            except Exception as e:
                last = e
                if attempt < RETRIES - 1:
                    self.sleep(BACKOFF_BASE_S * 2 ** attempt)
        raise WriteFailed(f"Write of {len(batch)} points to {bucket!r} failed after {RETRIES} attempts: "
                          f"{type(last).__name__}: {cfg.scrub(last)}")

    def write_points(self, points):
        total = 0
        for batch in batches(points):
            self._write_batch(batch, self.bucket)
            total += len(batch)
        return total

    def write_dataframe(self, df, site, pump_id):
        return self.write_points(build_points(df, site, pump_id))   # no-data rows are skipped here

    def close(self):
        try:
            if self._api is not None:
                self._api.close()
            self.client.close()
        except Exception:
            pass
