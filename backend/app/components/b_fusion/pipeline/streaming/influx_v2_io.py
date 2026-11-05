"""
influx_v2_io.py  --  READ-ONLY access to the raw InfluxDB 2.x bucket ("pumps").

This module has no write code. The bucket comes only from settings_live
(INFLUX_BUCKET, default "pumps"); callers cannot pass another one. Writing
lives in influx_v2_writer.py, with its own client and token.

  health_check(client)                          -> (ok, message)
  field_keys(measurement, start, stop)          -> field names present (Flux schema)
  read_measurement(measurement, start, stop, pump_id, site)
        -> ONE tidy DataFrame: tz-aware UTC DatetimeIndex, one column per field.
           Empty result -> empty DataFrame (never an exception).
"""

import re
import warnings

import pandas as pd

import settings_live as cfg

_SAFE = re.compile(r"^[A-Za-z0-9_.\-]+$")
# non-field columns that Flux pivot leaves in the frame
_META_COLUMNS = {"result", "table", "site", "pump_id", "node", "type", "topic", "_time"}


class InfluxUnavailable(RuntimeError):
    """The server cannot be reached (usually: SSH tunnel is closed)."""


class InfluxReadError(RuntimeError):
    """The server answered, but the query failed."""


def get_client():
    """Read-only client (INFLUX_TOKEN). Imported lazily so unit tests need no server."""
    cfg.require_token(cfg.TOKEN_READ, "read-only token for the raw bucket")
    from influxdb_client import InfluxDBClient
    return InfluxDBClient(url=cfg.get_url(), token=cfg._token_value(cfg.TOKEN_READ),
                          org=cfg.get_org(), timeout=cfg.HTTP_TIMEOUT_MS)


def health_check(client=None):
    """Returns (ok, message). Never raises; never includes the token."""
    try:
        client = client or get_client()
        if client.ping():
            return True, f"InfluxDB reachable at {cfg.get_url()}"
        return False, cfg.TUNNEL_MESSAGE
    except SystemExit:
        raise
    except Exception as e:
        return False, f"{cfg.TUNNEL_MESSAGE} ({type(e).__name__}: {cfg.scrub(e)})"


def _flux_str(value):
    if not _SAFE.match(str(value)):
        raise ValueError(f"Unsafe value for a Flux string: {value!r}")
    return f'"{value}"'


def _rfc3339(ts):
    ts = pd.Timestamp(ts)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def build_query(measurement, start, stop, pump_id, site):
    """Flux for one measurement. No group(): A2 mixes float and boolean fields and Flux
    cannot pivot those together ("schema collision"). Series that differ only in tags
    (type/topic) come back as separate frames and are merged by timestamp in _tidy()."""
    return f'''
from(bucket: {_flux_str(cfg.get_bucket())})
  |> range(start: {_rfc3339(start)}, stop: {_rfc3339(stop)})
  |> filter(fn: (r) => r._measurement == {_flux_str(measurement)})
  |> filter(fn: (r) => r.pump_id == {_flux_str(pump_id)} and r.site == {_flux_str(site)})
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
'''


def _empty():
    return pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC", name="time"))


def _tidy(result):
    """query_data_frame returns a DataFrame or a list of them: concatenate, clean, index."""
    frames = [result] if isinstance(result, pd.DataFrame) else list(result or [])
    frames = [f for f in frames if f is not None and not f.empty]
    if not frames:
        return _empty()
    df = pd.concat(frames, ignore_index=True)
    if "_time" not in df.columns:
        return _empty()
    df.index = pd.DatetimeIndex(pd.to_datetime(df["_time"], utc=True), name="time")
    drop = [c for c in df.columns if c in _META_COLUMNS or c.startswith("_")]
    df = df.drop(columns=drop)
    df = df[~df.index.isna()].sort_index()
    if df.index.has_duplicates:
        df = df.groupby(level=0).last()
    return df.dropna(axis=1, how="all") if not df.empty else _empty()


def read_measurement(measurement, start, stop, pump_id=None, site=None, client=None):
    client = client or get_client()
    query = build_query(measurement, start, stop,
                        pump_id if pump_id is not None else cfg.get_pump_id(),
                        site if site is not None else cfg.get_site())
    try:
        result = client.query_api().query_data_frame(query, org=cfg.get_org())
    except SystemExit:
        raise
    except Exception as e:
        name = type(e).__name__
        text = cfg.scrub(e)
        if any(k in (name + text).lower() for k in ("connection", "timeout", "timed out", "refused", "max retries")):
            raise InfluxUnavailable(f"{cfg.TUNNEL_MESSAGE} ({name})") from None
        raise InfluxReadError(f"Flux query for {measurement!r} failed: {name}: {text}") from None
    return _tidy(result)


def field_keys(measurement, start, stop, client=None):
    """Field names present in `measurement` between start and stop (never hardcoded)."""
    client = client or get_client()
    query = f'''
import "influxdata/influxdb/schema"
schema.measurementFieldKeys(bucket: {_flux_str(cfg.get_bucket())},
  measurement: {_flux_str(measurement)}, start: {_rfc3339(start)}, stop: {_rfc3339(stop)})
'''
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")          # "no pivot()" hint is irrelevant here
            result = client.query_api().query_data_frame(query, org=cfg.get_org())
    except Exception as e:
        raise InfluxReadError(f"Schema query failed: {type(e).__name__}: {cfg.scrub(e)}") from None
    frames = [result] if isinstance(result, pd.DataFrame) else list(result or [])
    names = set()
    for f in frames:
        if f is not None and "_value" in f.columns:
            names.update(f["_value"].dropna().astype(str))
    return sorted(names)
