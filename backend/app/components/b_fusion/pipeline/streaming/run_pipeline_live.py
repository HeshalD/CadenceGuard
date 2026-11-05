"""
run_pipeline_live.py  --  Component B for the live_v2 source (real InfluxDB 2.x, Flux).

Every POLL_S seconds:
  1. refresh the local raw-message cache (one 25 h seed read, then only the newest minutes)
  2. find the COMPLETED 5-min bins after the cursor (see live_pipeline: completeness + grace)
  3. compute features / WAI / PSI / availability flags
  4. append them to data/live/fused_features.csv   (FIRST; first-wins, warns on differing values)
  5. with --write-influx: write them to INFLUX_OUT_BUCKET; ONLY THEN advance the cursor in
     data/live/pipeline_state_live.json. On a failed write the cursor stays and the next
     cycle retries; the loop never crashes on a write or read failure.

Without --write-influx this is a DRY RUN: the CSV is still written, nothing goes to
InfluxDB, and the cursor lives in memory only (state file untouched).

Usage:
  python streaming\\run_pipeline_live.py --once                      dry run, one pass
  python streaming\\run_pipeline_live.py --from "2026-11-20T00:00:00Z"
  python streaming\\run_pipeline_live.py --write-influx              real run, writes the output bucket
Stop with Ctrl+C. Needs INFLUX_TOKEN (and INFLUX_WRITE_TOKEN with --write-influx) in the environment.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "data_prep"))

import argparse
import json
import os
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import influx_v2_writer as iw
import live_cache as lc
import live_pipeline as lp
import settings_live as cfg

ID_COLUMNS = ["site", "pump_id", "data_source", "fv"]


def log(msg):
    print(f"[{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}Z] {cfg.scrub(msg)}", flush=True)


# ------------------------------------------------------------------ cursor
def read_state(path, pump_id, site):
    """Saved cursor (tz-aware UTC) or None. A state saved for another pump/site/fv is ignored."""
    try:
        data = json.loads(Path(path).read_text())
        if (data.get("pump_id"), data.get("site"), data.get("fv")) != (pump_id, site, cfg.FEATURE_VERSION):
            log("State file belongs to another pump/site/feature version; ignoring it.")
            return None
        return lp.to_utc(data["next_start"])
    except (OSError, ValueError, KeyError):
        return None


def save_state(path, next_start, pump_id, site):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"next_start": next_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               "pump_id": pump_id, "site": site, "fv": cfg.FEATURE_VERSION}))
    os.replace(tmp, path)


# ------------------------------------------------------------------ local CSV (append-only, first wins)
def _key(df):
    return list(zip(df["timestamp"], df["pump_id"], df["fv"]))


def _differs(a, b):
    if isinstance(a, (bool, np.bool_)) or isinstance(b, (bool, np.bool_)):
        return bool(a) != bool(b)
    return not (pd.isna(a) and pd.isna(b)) and not (
        pd.notna(a) and pd.notna(b) and np.isclose(float(a), float(b), rtol=1e-9, atol=1e-12))


def to_csv_frame(feats, site, pump_id):
    out = feats.copy()
    out.insert(0, "timestamp", out.index.strftime("%Y-%m-%dT%H:%M:%SZ"))
    for i, (name, value) in enumerate(zip(ID_COLUMNS, (site, pump_id, cfg.DATA_SOURCE_TAG, cfg.FEATURE_VERSION))):
        out.insert(1 + i, name, value)
    return out.reset_index(drop=True)


def append_csv(feats, site, pump_id, path):
    """Append rows whose (timestamp, pump_id, fv) are new. Existing rows are never changed;
    a re-run that produces different values is logged. Returns the number of rows appended."""
    path = Path(path)
    new = to_csv_frame(feats, site, pump_id)
    if new.empty:
        return 0
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        new.to_csv(path, index=False)
        return len(new)

    old = pd.read_csv(path)
    old_keys = set(_key(old))
    seen = new[[k in old_keys for k in _key(new)]]
    if len(seen):
        merged = old.set_index(["timestamp", "pump_id", "fv"]).sort_index()
        changed = set()
        for _, row in seen.iterrows():
            ref = merged.loc[(row["timestamp"], row["pump_id"], row["fv"])]
            for col in feats.columns:
                if col in ref.index and _differs(row[col], ref[col]):
                    changed.add(col)
        if changed:
            log(f"WARNING: re-run produced different values for {len(seen)} existing timestamp(s) "
                f"(kept the old ones, first wins). Columns: {sorted(changed)[:8]}")
    fresh = new[[k not in old_keys for k in _key(new)]]
    if fresh.empty:
        return 0
    if set(fresh.columns) - set(old.columns):               # new passthrough columns: rewrite with the union header
        union = list(old.columns) + [c for c in fresh.columns if c not in old.columns]
        tmp = path.with_suffix(".tmp")
        pd.concat([old, fresh]).reindex(columns=union).to_csv(tmp, index=False)
        os.replace(tmp, path)
    else:
        fresh.reindex(columns=list(old.columns)).to_csv(path, mode="a", header=False, index=False)
    return len(fresh)


# ------------------------------------------------------------------ one runner
class LiveRunner:
    def __init__(self, read_fn, writer, now_fn, next_start, write_influx, weather_fn=None,
                 pump_id=None, site=None, baseline_fn=None, state_file=None, csv_file=None,
                 cache_dir=None, max_hours=12.0):
        self.read_fn, self.writer, self.now_fn = read_fn, writer, now_fn
        self.pump_id = pump_id if pump_id is not None else cfg.get_pump_id()
        self.site = site if site is not None else cfg.get_site()
        self.next_start = lp.to_utc(next_start)
        self.write_influx = write_influx
        self.weather_fn = weather_fn or (lambda: lp.load_weather())
        self.baseline_fn = baseline_fn or (lambda: lp.load_baseline_real())
        self.state_file = state_file or cfg.STATE_FILE_LIVE
        self.csv_file = csv_file or cfg.OUTPUT_CSV_LIVE
        self.max_hours = max_hours
        self.no_data_rows = 0          # rows with no numeric data this run: in the CSV, not in InfluxDB
        self.mech = lc.StreamCache(cfg.MEASUREMENT_MECH, self.site, self.pump_id, cache_dir)
        self.water = lc.StreamCache(cfg.MEASUREMENT_WATER, self.site, self.pump_id, cache_dir)

    def _refresh_caches(self, now):
        seed = (self.next_start - lp.LOOKBACK).floor("5min")
        for cache, measurement in ((self.mech, cfg.MEASUREMENT_MECH), (self.water, cfg.MEASUREMENT_WATER)):
            lc.refresh(cache, lambda a, b, m=measurement: self.read_fn(m, a, b), now, seed,
                       reopen_from=self.next_start)
            cache.prune(seed - pd.Timedelta(hours=1))

    def cycle(self):
        """One polling cycle. Returns (status, feats): status in
        'processed' | 'idle' | 'write_failed' | 'read_failed'."""
        now = lp.to_utc(self.now_fn())
        try:
            self._refresh_caches(now)
        except Exception as e:                                 # tunnel closed, query error ...
            log(f"Read failed, will retry next cycle: {type(e).__name__}: {e}")
            return "read_failed", None

        new_end = lp.completed_end(self.mech.last_ts(), self.water.last_ts(), now)
        new_end = min(new_end, self.next_start + pd.Timedelta(hours=self.max_hours)).floor("5min")
        if new_end <= self.next_start:
            return "idle", None

        fetch_start = (self.next_start - lp.LOOKBACK).floor("5min")
        stop = new_end + pd.Timedelta(minutes=1)
        feats = lp.process_window(self.mech.window(fetch_start, stop), self.water.window(fetch_start, stop),
                                  self.weather_fn(), self.next_start, new_end, self.baseline_fn(), self.pump_id)

        added = append_csv(feats, self.site, self.pump_id, self.csv_file)         # local CSV FIRST
        no_data = int(iw.no_data_mask(feats).sum())      # kept in the CSV, never written to InfluxDB
        self.no_data_rows += no_data
        if self.write_influx:
            try:
                n = self.writer.write_dataframe(feats, self.site, self.pump_id)   # then InfluxDB
            except Exception as e:                                                # cursor NOT advanced
                log(f"ERROR writing {len(feats)} bins to InfluxDB; cursor kept at {self.next_start}, "
                    f"will retry next cycle: {type(e).__name__}: {e}")
                return "write_failed", feats
            save_state(self.state_file, new_end, self.pump_id, self.site)        # only after success
            log(f"Wrote {n} points to {cfg.get_out_bucket()}; cursor -> {new_end}")
        self.next_start = new_end
        log(f"{feats.index.min()} -> {feats.index.max()} | bins={len(feats)} | csv+{added} | "
            f"WAI avail={int(feats['wai_available'].sum())} PSI avail={int(feats['psi_available'].sum())} "
            f"calibrated={int(feats['calibrated_inputs'].sum())} | no-data rows (CSV only): {no_data}")
        return "processed", feats


# ------------------------------------------------------------------ entry point
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--from", dest="start", default=None, help="first 5-min bin to process (UTC)")
    p.add_argument("--poll", type=float, default=cfg.POLL_S, help="seconds between polls")
    p.add_argument("--max-hours", type=float, default=12.0, help="max hours of bins per cycle")
    p.add_argument("--once", action="store_true", help="process what is complete, then exit")
    p.add_argument("--write-influx", action="store_true", help="write to INFLUX_OUT_BUCKET (default: dry run)")
    p.add_argument("--source", default=None, help="accepted for symmetry with run_pipeline.py; must be live_v2")
    args = p.parse_args(argv)

    if cfg.resolve_source(args.source or "live_v2") != "live_v2":
        sys.exit("run_pipeline_live.py only serves --source live_v2.")
    if args.write_influx:                                       # fail before processing anything
        cfg.require_token(cfg.TOKEN_WRITE, "needed for --write-influx")
    cfg.require_token(cfg.TOKEN_READ, "read-only token for the raw bucket")

    import influx_v2_io as io
    import fetch_recent_weather as fw

    client = io.get_client()
    ok, msg = io.health_check(client)
    if not ok:
        sys.exit(msg)
    log(msg)

    # the output must match the declared schema before anything is processed
    iw.verify_columns(lp.process_window(None, None, None, "2026-01-01T00:00:00Z", "2026-01-01T00:05:00Z", None))

    pump_id, site = cfg.get_pump_id(), cfg.get_site()
    if cfg.is_placeholder_pump(pump_id):
        log("pump_id is the placeholder 'test': rows are flagged placeholder_pump_id=true "
            "and must never be used for training.")
    if args.start:
        start = lp.to_utc(args.start).floor("5min")
    else:
        start = (read_state(cfg.STATE_FILE_LIVE, pump_id, site)
                 or (pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=cfg.DEFAULT_START_OFFSET_HOURS)).floor("5min"))
    if lp.load_baseline_real() is None:
        log("No real baseline (data/live/baseline_stats_real.json): WAI/PSI will be NaN, flags false.")

    weather = {"df": lp.load_weather(), "t": 0.0}

    def weather_fn():
        first = weather["t"] == 0.0                              # refresh on start, then every 6 h
        if first or time.monotonic() - weather["t"] > fw.REFRESH_HOURS * 3600:
            _, message = fw.refresh(force=True)
            log(message)
            weather.update(df=lp.load_weather(), t=time.monotonic())
        return weather["df"]

    writer = iw.Writer() if args.write_influx else None
    runner = LiveRunner(
        read_fn=lambda m, a, b: io.read_measurement(m, a, b, pump_id, site, client=client),
        writer=writer, now_fn=lambda: pd.Timestamp.now(tz="UTC"), next_start=start,
        write_influx=args.write_influx, weather_fn=weather_fn, pump_id=pump_id, site=site,
        max_hours=args.max_hours)

    log(f"Live pipeline started ({'WRITING to ' + cfg.get_out_bucket() if args.write_influx else 'DRY RUN'}). "
        f"Next bin: {runner.next_start}. Ctrl+C to stop.")
    try:
        while True:
            status, _ = runner.cycle()
            if status == "processed":
                continue                                         # more may be waiting
            if args.once:
                log(f"Done ({status}).")
                break
            time.sleep(args.poll)
    except KeyboardInterrupt:
        log(f"Stopped. Next bin to process: {runner.next_start}")
    finally:
        log(f"Rows with no numeric data this run (kept in the CSV, not written to InfluxDB): {runner.no_data_rows}")
        if writer:
            writer.close()
        client.close()


if __name__ == "__main__":
    main()
