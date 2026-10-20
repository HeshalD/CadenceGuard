"""
replay_to_influx.py

Simulates LIVE sensors: feeds a slice of the synthetic data (plus the real
Badulla rainfall) into InfluxDB in timed chunks, so the dynamic pipeline
has a "live" source before A1/A2 real data exists.

Writes three tables:
  mechanical_raw     (vibration, temperature, current)   tag: pump_id   [1-min resolution]
  waterquality_raw   (pH, turbidity, conductivity)       tag: pump_id   [5-min resolution]
  weather_raw        (rainfall_mm, temp max/min, humidity)              [daily]

Timeline:
  [data start] -- baseline (not replayed) -- | warm-up 1 day (instant) | replay N days (chunked)

Options:
  --days N        days of data to replay (default 7)
  --start-day N   day (after data start) where the replay begins (default 14,
                  i.e. right after the baseline period used by baseline_stats.py)
  --seconds S     real seconds between chunks (default 2)
  --loop          when the slice ends, replay it again with timestamps shifted
                  forward, so the stream never runs dry (stop with Ctrl+C)

Re-running without --loop is safe: same timestamp + tag overwrites the same point.

Examples:
  python replay_to_influx.py --days 1 --seconds 0.5     (quick test)
  python replay_to_influx.py                            (7-day demo, ~6 min)
  python replay_to_influx.py --loop                     (non-stop demo)
"""

from paths import DATA

import argparse
import time
import pandas as pd
from influx_io import get_client, write_df, count_rows

MECH_CSV = DATA / "synthetic_mechanical.csv"
WATER_CSV = DATA / "synthetic_waterquality.csv"
RAIN_CSV = DATA / "badulla_rainfall_1year.csv"

DEFAULT_START_DAY = 14  # must match BASELINE_DAYS in baseline_stats.py
WARMUP_DAYS = 1         # history written instantly so rolling/lag features have a lookback
CHUNK_MINUTES = 60      # amount of data time written per step
MECH_FREQ = "1min"      # downsample 10s mechanical data (3M+ rows is too heavy for a demo)
ZERO = pd.Timedelta(0)


def load_data():
    print("Loading CSVs (the mechanical file is large, this can take a minute)...")
    mech = pd.read_csv(MECH_CSV, usecols=["timestamp", "vibration", "temperature", "current"],
                       parse_dates=["timestamp"]).set_index("timestamp")
    mech = mech.resample(MECH_FREQ).mean()

    water = pd.read_csv(WATER_CSV, usecols=["timestamp", "pH", "turbidity", "conductivity"],
                        parse_dates=["timestamp"]).set_index("timestamp")

    rain = pd.read_csv(RAIN_CSV, parse_dates=["date"]).set_index("date")
    return mech, water, rain


def window(df, start, end, offset=ZERO):
    out = df[(df.index >= start) & (df.index < end)]
    if offset != ZERO:
        out = out.copy()
        out.index = out.index + offset
    return out


def write_window(client, mech, water, rain, start, end, offset=ZERO):
    m = window(mech, start, end, offset).assign(pump_id="pump1")
    w = window(water, start, end, offset).assign(pump_id="pump1")
    r = window(rain, start, end, offset)
    nm = write_df(m, "mechanical_raw", ["pump_id"], client)
    nw = write_df(w, "waterquality_raw", ["pump_id"], client)
    nr = write_df(r, "weather_raw", [], client)
    return nm, nw, nr


def print_counts(client):
    print("\nRow counts:")
    for table in ["mechanical_raw", "waterquality_raw", "weather_raw"]:
        print(f"  {table}: {count_rows(table, client)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=2.0,
                        help="real seconds to wait between chunks (default 2)")
    parser.add_argument("--days", type=int, default=7,
                        help="days of data to replay (default 7)")
    parser.add_argument("--start-day", type=int, default=DEFAULT_START_DAY,
                        help="day after data start where the replay begins (default 14)")
    parser.add_argument("--loop", action="store_true",
                        help="replay the slice again (timestamps shifted forward) until Ctrl+C")
    args = parser.parse_args()

    mech, water, rain = load_data()
    client = get_client()

    t0 = water.index.min()
    data_end = water.index.max() + pd.Timedelta(minutes=5)
    replay_start = t0 + pd.Timedelta(days=args.start_day)
    replay_end = min(replay_start + pd.Timedelta(days=args.days), data_end)
    warm_start = max(t0, replay_start - pd.Timedelta(days=WARMUP_DAYS))

    print(f"\nData starts:   {t0}")
    print(f"Warm-up:       {warm_start} -> {replay_start} (written instantly)")
    print(f"Live replay:   {replay_start} -> {replay_end} "
          f"({CHUNK_MINUTES} min of data every {args.seconds}s)"
          f"{'  [LOOP ON, Ctrl+C to stop]' if args.loop else ''}\n")

    nm, nw, nr = write_window(client, mech, water, rain, warm_start, replay_start)
    print(f"Warm-up written: {nm} mechanical, {nw} water quality, {nr} weather rows")

    chunk = pd.Timedelta(minutes=CHUNK_MINUTES)
    slice_length = replay_end - replay_start
    offset = ZERO
    pass_no = 1
    step = 0

    try:
        while True:
            current = replay_start
            while current < replay_end:
                nxt = min(current + chunk, replay_end)
                nm, nw, nr = write_window(client, mech, water, rain, current, nxt, offset)
                step += 1
                print(f"[{step:>4}] {current + offset} -> {nxt + offset}  "
                      f"mech={nm} water={nw} weather={nr}")
                time.sleep(args.seconds)
                current = nxt

            if not args.loop:
                break
            offset += slice_length
            pass_no += 1
            print(f"\n--- loop pass {pass_no}: timestamps shifted forward by {offset} ---\n")
    except KeyboardInterrupt:
        print("\nStopped by user (Ctrl+C).")

    print_counts(client)


if __name__ == "__main__":
    main()