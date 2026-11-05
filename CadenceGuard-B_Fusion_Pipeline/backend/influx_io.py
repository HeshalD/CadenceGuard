"""
influx_io.py

All InfluxDB reads/writes for Component B go through this module.
Token is read from .env (INFLUXDB_TOKEN) -- never hardcode it.

Main helpers:
  write_df(df, table, tag_columns)   -> write a DataFrame (DatetimeIndex) to a table
  query_table(table, after, up_to)   -> read rows newer than `after` (naive UTC timestamps)
  count_rows(table)                  -> number of rows in a table

Run this file directly (python influx_io.py) for a quick self-test.
"""

import os
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from influxdb_client_3 import InfluxDBClient3

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

HOST = os.getenv("INFLUXDB_HOST", "http://localhost:8181")
DATABASE = os.getenv("INFLUXDB_DATABASE", "component_b_v4_rain2")
TOKEN = os.getenv("INFLUXDB_TOKEN")


def get_client():
    if not TOKEN:
        raise ValueError("INFLUXDB_TOKEN not found. Check your .env file.")
    return InfluxDBClient3(host=HOST, token=TOKEN, database=DATABASE)


def _iso(ts):
    return pd.Timestamp(ts).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_missing_table(err):
    return "not found" in str(err).lower()


def _is_file_limit(err):
    return "exceeding the file limit" in str(err)


def write_df(df, table, tag_columns=(), client=None):
    """Write a DataFrame to `table`.
    - df must have a DatetimeIndex (naive timestamps are treated as UTC)
    - columns in tag_columns are written as tags, everything else as float fields
    - writing the same timestamp + tags again overwrites the old point (safe to re-run)
    """
    if df.empty:
        return 0
    client = client or get_client()

    out = df.copy()
    idx = pd.DatetimeIndex(out.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    out.index = idx
    out.index.name = "time"
    out = out.reset_index()

    for col in out.columns:
        if col != "time" and col not in tag_columns:
            out[col] = out[col].astype(float)

    client.write(
        record=out,
        data_frame_measurement_name=table,
        data_frame_timestamp_column="time",
        data_frame_tag_columns=list(tag_columns),
    )
    return len(out)


def query_table(table, after=None, up_to=None, client=None):
    """Return rows of `table` with after < time <= up_to as a DataFrame
    indexed by naive UTC timestamps. Empty DataFrame if table doesn't exist yet."""
    client = client or get_client()

    conditions = []
    if after is not None:
        conditions.append(f"time > '{_iso(after)}'")
    if up_to is not None:
        conditions.append(f"time <= '{_iso(up_to)}'")
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"SELECT * FROM {table}{where} ORDER BY time"

    try:
        df = client.query(sql).to_pandas()
    except Exception as e:
        if _is_missing_table(e):
            return pd.DataFrame()
        if _is_file_limit(e) and after is not None and up_to is not None:
            # InfluxDB 3 Core refuses queries touching too many parquet files:
            # split the range in half and stitch the results together.
            lo, hi = pd.Timestamp(after), pd.Timestamp(up_to)
            if hi - lo > pd.Timedelta(minutes=10):
                mid = lo + (hi - lo) / 2
                parts = [query_table(table, lo, mid, client),
                         query_table(table, mid, hi, client)]
                parts = [p for p in parts if not p.empty]
                return pd.concat(parts) if parts else pd.DataFrame()
        raise

    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True).dt.tz_localize(None)
    return df.set_index("time")


def count_rows(table, client=None):
    client = client or get_client()
    try:
        result = client.query(f"SELECT COUNT(*) AS n FROM {table}").to_pandas()
        return int(result["n"].iloc[0])
    except Exception as e:
        if _is_missing_table(e):
            return 0
        raise


if __name__ == "__main__":
    # Self-test: write 100 rows, read back only the newer half
    client = get_client()
    end = pd.Timestamp.utcnow().tz_localize(None).floor("min")
    idx = pd.date_range(end=end, periods=100, freq="1min")
    test_df = pd.DataFrame({"value": range(100), "pump_id": "pump1"}, index=idx)

    n = write_df(test_df, "io_selftest", tag_columns=["pump_id"], client=client)
    print(f"Wrote {n} rows to io_selftest")

    cutoff = idx[49]
    newer = query_table("io_selftest", after=cutoff, client=client)
    print(f"Rows newer than {cutoff}: {len(newer)} (expected 50)")
    print(newer.head(3))
    print("Total rows in io_selftest:", count_rows("io_selftest", client=client))