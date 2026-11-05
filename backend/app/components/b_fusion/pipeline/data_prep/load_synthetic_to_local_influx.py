"""
load_synthetic_to_local_influx.py
==================================
Writes the generated synthetic A1/A2 data (v4) directly into your LOCAL InfluxDB 2.x instance.

STRICT LOCAL SAFETY:
  - Asserts the target host is strictly 'localhost' or '127.0.0.1'.
  - Refuses to write to any remote, cloud, or external IP.
  - Target bucket: INFLUX_BUCKET (default 'pumps').

Measurements written:
  - 'mech'  (54 fields + 5 tags: site, pump_id, node, type, topic)
  - 'water' (fields + booleans, NaN omitted + 5 tags)

Usage:
  python data_prep/load_synthetic_to_local_influx.py [--url http://localhost:8086] [--bucket pumps] [--batch-size 1000]
"""

import os
import sys
import argparse
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
from dotenv import load_dotenv

# Ensure streaming/ paths can be resolved
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
from paths import DATA

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

TAG_COLUMNS = ["site", "pump_id", "node", "type", "topic"]
ALLOWED_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def verify_strictly_local(url: str):
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if hostname not in ALLOWED_LOCAL_HOSTS:
        sys.exit(
            f"[FATAL SAFETY STOP] Target URL '{url}' is NOT a local host!\n"
            f"This script only writes to local InfluxDB ({', '.join(ALLOWED_LOCAL_HOSTS)}).\n"
            f"Halting to prevent accidental writes to cloud or remote endpoints."
        )


def get_influx_client(url: str, token: str, org: str):
    try:
        from influxdb_client import InfluxDBClient
    except ImportError:
        sys.exit("Missing 'influxdb-client'. Install it with: pip install influxdb-client")

    return InfluxDBClient(url=url, token=token, org=org, timeout=30_000)


def write_dataframe_in_batches(client, bucket: str, org: str, df: pd.DataFrame, measurement: str, batch_size: int = 1000):
    from influxdb_client import Point
    from influxdb_client.client.write_api import SYNCHRONOUS

    write_api = client.write_api(write_options=SYNCHRONOUS)

    tag_cols = [c for c in TAG_COLUMNS if c in df.columns]
    field_cols = [c for c in df.columns if c not in tag_cols]

    total_rows = len(df)
    print(f"  Ingesting '{measurement}' ({total_rows} rows, {len(field_cols)} fields)...")

    points = []
    written_count = 0

    for ts, row in df.iterrows():
        p = Point(measurement).time(ts)

        # Tags
        for tag in tag_cols:
            val = row[tag]
            if pd.notna(val):
                p = p.tag(tag, str(val))

        # Fields (skip NaN / null)
        has_field = False
        for col in field_cols:
            val = row[col]
            if pd.isna(val):
                continue
            if isinstance(val, (bool,)):
                p = p.field(col, bool(val))
                has_field = True
            elif isinstance(val, (int, float)):
                p = p.field(col, float(val))
                has_field = True

        if has_field:
            points.append(p)

        if len(points) >= batch_size:
            write_api.write(bucket=bucket, org=org, record=points)
            written_count += len(points)
            points = []
            print(f"    Written {written_count}/{total_rows} rows...", end="\r", flush=True)

    if points:
        write_api.write(bucket=bucket, org=org, record=points)
        written_count += len(points)

    print(f"    Done: {written_count}/{total_rows} rows written to '{measurement}'.")


def main():
    parser = argparse.ArgumentParser(description="Write synthetic A1/A2 data to LOCAL InfluxDB.")
    parser.add_argument("--url", default=None, help="InfluxDB URL (must be localhost / 127.0.0.1)")
    parser.add_argument("--token", default=None, help="InfluxDB Token (defaults to INFLUX_TOKEN or INFLUXDB_TOKEN in .env)")
    parser.add_argument("--org", default=None, help="InfluxDB Org (default 'cadenceguard')")
    parser.add_argument("--bucket", default=None, help="Target raw bucket (default 'pumps')")
    parser.add_argument("--batch-size", type=int, default=1000, help="Batch size (default 1000)")
    parser.add_argument("--mech-file", default=None, help="Path to synthetic_mech_v4.csv")
    parser.add_argument("--water-file", default=None, help="Path to synthetic_water_v4.csv")
    args = parser.parse_args()

    url = args.url or os.getenv("INFLUX_URL", "http://localhost:8086")
    org = args.org or os.getenv("INFLUX_ORG", "cadenceguard")
    bucket = args.bucket or os.getenv("INFLUX_BUCKET", "pumps")
    token = args.token or os.getenv("INFLUX_TOKEN") or os.getenv("INFLUXDB_TOKEN")

    verify_strictly_local(url)

    if not token:
        sys.exit(
            "ERROR: InfluxDB Token is missing!\n"
            "Set INFLUX_TOKEN (or INFLUXDB_TOKEN) in your .env or pass --token."
        )

    mech_path = Path(args.mech_file) if args.mech_file else DATA / "live" / "synthetic_mech_v4.csv"
    water_path = Path(args.water_file) if args.water_file else DATA / "live" / "synthetic_water_v4.csv"

    if not mech_path.exists():
        sys.exit(f"Error: {mech_path} not found. Run 'python data_prep/generate_synthetic_v4.py' first.")
    if not water_path.exists():
        sys.exit(f"Error: {water_path} not found. Run 'python data_prep/generate_synthetic_v4.py' first.")

    print(f"Connecting to LOCAL InfluxDB at {url} (Org: '{org}', Bucket: '{bucket}')...")
    client = get_influx_client(url=url, token=token, org=org)

    # Health check
    try:
        health = client.health()
        if health.status != "pass":
            sys.exit(f"Local InfluxDB health check failed: {health.message}")
        print("  Local InfluxDB health: READY")
    except Exception as e:
        sys.exit(
            f"Cannot connect to local InfluxDB at {url}: {e}\n"
            "Make sure your local InfluxDB instance (Docker or standalone influxd) is started."
        )

    print(f"\nLoading CSV files from {DATA / 'live'}...")
    mech_df = pd.read_csv(mech_path, index_col="timestamp", parse_dates=True)
    water_df = pd.read_csv(water_path, index_col="timestamp", parse_dates=True)

    print("\nStarting write...")
    write_dataframe_in_batches(client, bucket=bucket, org=org, df=mech_df, measurement="mech", batch_size=args.batch_size)
    write_dataframe_in_batches(client, bucket=bucket, org=org, df=water_df, measurement="water", batch_size=args.batch_size)

    print("\nSUCCESS: All synthetic data successfully written to LOCAL InfluxDB!")


if __name__ == "__main__":
    main()
