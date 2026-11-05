"""
export_training_set.py  --  export TRAINING rows for Component C from the output bucket.

Reads measurement "fused_features" from INFLUX_OUT_BUCKET (never from the raw bucket)
for one pump_id and one fv over a time range, and keeps ONLY rows where
    placeholder_pump_id == false  AND  calibrated_inputs == true  AND  baseline_available == true
It prints how many rows each filter removed. Rows with pump_id=test or
placeholder_pump_id=true must never be used for training; pump_id "test" is refused outright.

Token: INFLUX_READ_OUT_TOKEN, falling back to INFLUX_WRITE_TOKEN (read from the environment only).

Usage:
  python streaming\\export_training_set.py --pump-id P1 --start 2026-12-01 --stop 2026-12-15 --out data\\live\\training_P1_v1.csv
"""

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

import settings_live as cfg

FILTERS = [                      # (column, required value) applied in this order
    ("placeholder_pump_id", False),
    ("calibrated_inputs", True),
    ("baseline_available", True),
]
_SAFE = re.compile(r"^[A-Za-z0-9_.\-]+$")
_META = {"result", "table", "site", "pump_id", "data_source", "fv"}


def apply_filters(df):
    """Returns (kept, removed) where removed maps filter column -> rows it removed.
    A missing column or a missing value fails the filter (the row is dropped)."""
    removed = {}
    for column, required in FILTERS:
        if column in df.columns:
            as_bool = df[column].map(lambda v: {"True": True, "False": False}.get(str(v)))   # NaN/other -> None
            keep = as_bool.map(lambda v: v is required)
        else:
            keep = pd.Series(False, index=df.index)
        removed[column] = int((~keep).sum())
        df = df[keep]
    return df, removed


def pick_token():
    for name in (cfg.TOKEN_READ_OUT, cfg.TOKEN_WRITE):
        if cfg.token_set(name):
            return name
    sys.exit(f"Neither {cfg.TOKEN_READ_OUT} nor {cfg.TOKEN_WRITE} is set. Set one in this shell and try again.")


def build_query(bucket, start, stop, pump_id, fv, site=None):
    if bucket == "pumps" or bucket == cfg.get_bucket():
        raise ValueError("The training export reads the output bucket only, never the raw bucket.")
    for value in (bucket, pump_id, fv, site or "x"):
        if not _SAFE.match(str(value)):
            raise ValueError(f"Unsafe value for a Flux string: {value!r}")
    a, b = (pd.Timestamp(t).tz_localize("UTC") if pd.Timestamp(t).tzinfo is None else pd.Timestamp(t).tz_convert("UTC")
            for t in (start, stop))
    site_filter = f' and r.site == "{site}"' if site else ""
    return f'''
from(bucket: "{bucket}")
  |> range(start: {a:%Y-%m-%dT%H:%M:%SZ}, stop: {b:%Y-%m-%dT%H:%M:%SZ})
  |> filter(fn: (r) => r._measurement == "{cfg.OUT_MEASUREMENT}")
  |> filter(fn: (r) => r.pump_id == "{pump_id}" and r.fv == "{fv}"{site_filter})
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
'''


def tidy(result):
    frames = [result] if isinstance(result, pd.DataFrame) else list(result or [])
    frames = [f for f in frames if f is not None and not f.empty]
    if not frames:
        return pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC", name="timestamp"))
    df = pd.concat(frames, ignore_index=True)
    df.index = pd.DatetimeIndex(pd.to_datetime(df["_time"], utc=True), name="timestamp")
    df = df.drop(columns=[c for c in df.columns if c in _META or c.startswith("_")])
    df = df.sort_index()
    return df.groupby(level=0).last() if df.index.has_duplicates else df


def export(client, pump_id, fv, start, stop, site=None):
    query = build_query(cfg.get_out_bucket(), start, stop, pump_id, fv, site)
    return tidy(client.query_api().query_data_frame(query, org=cfg.get_org()))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pump-id", required=True)
    p.add_argument("--fv", default=cfg.FEATURE_VERSION)
    p.add_argument("--start", required=True)
    p.add_argument("--stop", required=True)
    p.add_argument("--site", default=None)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    if args.pump_id == cfg.PLACEHOLDER_PUMP_ID:
        sys.exit("Refusing: pump_id 'test' is placeholder data and must never be used for training.")
    token_name = pick_token()
    from influxdb_client import InfluxDBClient
    client = InfluxDBClient(url=cfg.get_url(), token=cfg._token_value(token_name), org=cfg.get_org(),
                            timeout=cfg.HTTP_TIMEOUT_MS)
    try:
        df = export(client, args.pump_id, args.fv, args.start, args.stop, args.site)
    except Exception as e:
        sys.exit(f"Export failed: {type(e).__name__}: {cfg.scrub(e)}  ({cfg.TUNNEL_MESSAGE} if the tunnel is down)")
    finally:
        client.close()

    kept, removed = apply_filters(df)
    print(f"Rows read from {cfg.get_out_bucket()} (pump_id={args.pump_id}, fv={args.fv}): {len(df)}")
    for column, required in FILTERS:
        print(f"  removed by {column} == {str(required).lower()}: {removed[column]}")
    print(f"Rows kept: {len(kept)}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    kept.to_csv(out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
