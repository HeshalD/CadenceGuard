"""
run_pipeline.py

The DYNAMIC Component B pipeline. Keeps running and, every few seconds:
  1. reads new rows from InfluxDB (mechanical_raw, waterquality_raw, weather_raw)
     plus a 25-hour lookback so rolling / lag features are correct
  2. processes only COMPLETED 5-min bins (never a half-filled one)
  3. writes the new feature rows to the `fused_features` table
  4. saves its position in pipeline_state.json, so you can stop and restart
     without gaps or duplicates

Usage:
  python run_pipeline.py --from "2025-11-24"      first run: first bin to process
  python run_pipeline.py                          later runs: resume from state file
  python run_pipeline.py --once                   process what is available, then exit
  python run_pipeline.py --reset --from "..."     ignore the saved state

Live data (real InfluxDB 2): add --source live_v2 (or DATA_SOURCE=live_v2); see run_pipeline_live.py.

Start it BEFORE (or while) replay_to_influx.py is running to watch features appear live.
Use --from = the replay start date; the 1-day warm-up before it provides the lookback.
Stop with Ctrl+C.
"""

from paths import DATA

import argparse
import json
import os
import sys
import time
from datetime import datetime

import pandas as pd

from pipeline import load_baseline, process_window, LOOKBACK, COMMON_FREQ, BIN

STATE_FILE = DATA / "pipeline_state.json"
OUTPUT_TABLE = "fused_features"
MECH_STEP = pd.Timedelta(minutes=1)   # mechanical_raw is written at 1-min resolution


def read_state():
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE) as f:
        return pd.Timestamp(json.load(f)["next_start"])


def save_state(next_start):
    with open(STATE_FILE, "w") as f:
        json.dump({"next_start": str(next_start)}, f)


def process_cycle(next_start, max_hours, fetch, baseline):
    """One polling cycle.
    fetch(table, after, up_to) -> DataFrame of rows with after < time <= up_to.
    Returns (features, new_next_start); features is None if no complete bin is waiting."""
    fetch_start = (next_start - LOOKBACK).floor(COMMON_FREQ)
    horizon = next_start + pd.Timedelta(hours=max_hours)
    after = fetch_start - pd.Timedelta(seconds=1)
    up_to = horizon - pd.Timedelta(seconds=1)

    mech = fetch("mechanical_raw", after, up_to)
    water = fetch("waterquality_raw", after, up_to)
    if mech.empty or water.empty:
        return None, next_start

    # weather is daily: look back to midnight of the first day so the day's value is known
    rain = fetch("weather_raw", fetch_start.floor("D") - pd.Timedelta(seconds=1), up_to)

    # a 5-min bin is complete only when BOTH sources have covered all of it
    data_end = min(mech.index.max() + MECH_STEP, water.index.max() + BIN)
    new_end = min(data_end.floor(COMMON_FREQ), horizon)
    if new_end <= next_start:
        return None, next_start

    feats = process_window(mech, water, rain, next_start, new_end, baseline)
    return feats, new_end


def main():
    # data source: replay_v3 (this file, default) or live_v2 (real InfluxDB 2, see run_pipeline_live.py)
    from settings_live import resolve_source
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--source", default=None)
    if resolve_source(pre.parse_known_args()[0].source) == "live_v2":
        from run_pipeline_live import main as live_main
        return live_main(sys.argv[1:])

    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=None, help="replay_v3 (default) or live_v2; env DATA_SOURCE also works")
    parser.add_argument("--from", dest="start", default=None,
                        help="first 5-min bin to process, e.g. 2025-11-24 (overrides saved state)")
    parser.add_argument("--poll", type=float, default=5.0, help="seconds between checks when idle")
    parser.add_argument("--max-hours", type=float, default=12.0,
                        help="max hours of new data per cycle (keeps queries small)")
    parser.add_argument("--once", action="store_true", help="process available data, then exit")
    parser.add_argument("--reset", action="store_true", help="delete the saved state first")
    args = parser.parse_args()

    from influx_io import get_client, query_table, write_df   # imported here so tests need no database

    if args.reset and os.path.exists(STATE_FILE):
        os.remove(STATE_FILE)

    if args.start:
        next_start = pd.Timestamp(args.start).floor(COMMON_FREQ)
    else:
        next_start = read_state()
        if next_start is None:
            sys.exit('No saved state. First run needs a start time, e.g.  --from "2025-11-24"')

    client = get_client()
    baseline = load_baseline()

    def fetch(table, after, up_to):
        return query_table(table, after=after, up_to=up_to, client=client)

    print(f"Pipeline started. Next bin to process: {next_start}")
    print("Watching InfluxDB for new data (Ctrl+C to stop)\n")

    total = 0
    try:
        while True:
            feats = None
            try:
                feats, new_next = process_cycle(next_start, args.max_hours, fetch, baseline)
                if feats is not None and not feats.empty:
                    out = feats.assign(pump_id="pump1")
                    write_df(out, OUTPUT_TABLE, ["pump_id"], client)
                    save_state(new_next)
                    next_start = new_next
                    total += len(feats)
                    print(f"[{datetime.now():%H:%M:%S}] {feats.index.min()} -> {feats.index.max()} | "
                          f"rows={len(feats)} | WAI mean={feats['water_aggression_index'].mean():+.2f} "
                          f"max={feats['water_aggression_index'].max():+.2f} | "
                          f"PSI mean={feats['pump_stress_index'].mean():+.2f} | total={total}")
                    continue          # more data may be waiting, don't sleep
            except Exception as e:
                print(f"\n[error] {type(e).__name__}: {e}")
                if args.once:
                    raise

            if args.once:
                print("Nothing more to process.")
                break
            print(f"Waiting for new data after {next_start} ...      ", end="\r", flush=True)
            time.sleep(args.poll)
    except KeyboardInterrupt:
        print(f"\nStopped. Rows written this session: {total}. Resume point saved: {next_start}")


if __name__ == "__main__":
    main()