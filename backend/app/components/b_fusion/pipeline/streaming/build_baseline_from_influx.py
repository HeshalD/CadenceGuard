"""
build_baseline_from_influx.py

Builds the REAL baseline for live mode from a HEALTHY period that YOU choose.
Never run automatically. Reads (read-only) from the raw bucket and writes
data/live/baseline_stats_real.json. data/baseline_stats.json (synthetic) is never
read or touched.

Only 5-min bins in which EVERY baseline input is present (no forward-fill, at least
MIN_MSGS_PER_BIN messages per input) count towards --min-bins. Below that the script
refuses and writes nothing.

Usage:
  python streaming\\build_baseline_from_influx.py --start 2026-11-01 --stop 2026-11-15
  python streaming\\build_baseline_from_influx.py --start ... --stop ... --min-bins 4032 --overwrite

Times are UTC. A naive time such as "2026-11-01" is taken as UTC.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import field_map as fm
import live_pipeline as lp
import settings_live as cfg

DEFAULT_MIN_BINS = 4032            # 14 days of 5-min bins
CHUNK = pd.Timedelta(days=1)

STAT_INPUTS = {                    # baseline key -> (binned column, transform)
    "pH_dev": "pH",
    "turbidity": "turbidity",
    "tds": "tds",
    "vibration": "vibration",
    "temperature": "temperature",
    "current": "current",
}


class BaselineTooSmall(Exception):
    pass


def baseline_inputs(binned):
    """DataFrame with the baseline inputs (pH_dev, turbidity, ...) for the bins where ALL are present."""
    frame = pd.DataFrame(index=binned.index)
    for key, col in STAT_INPUTS.items():
        frame[key] = (binned[col] - 7.0).abs() if key == "pH_dev" else binned[col]
    return frame.dropna()


def compute_baseline(binned, start, stop, pump_id, site, min_bins=DEFAULT_MIN_BINS):
    """binned: output of live_pipeline.bin_frame(..., ffill=False). Raises BaselineTooSmall."""
    complete = baseline_inputs(binned)
    if len(complete) < min_bins:
        raise BaselineTooSmall(
            f"Refusing to build a baseline: only {len(complete)} usable 5-min bins "
            f"(of {len(binned)} in the period) but --min-bins is {min_bins}. "
            "A usable bin has every baseline input present (pH, turbidity, tds, vibration, "
            "temperature, current). Choose a longer / healthier period or wait for more data.")
    return {
        "fv": cfg.FEATURE_VERSION,
        "source": "live_v2",
        "pump_id": pump_id,
        "site": site,
        "placeholder_pump_id": cfg.is_placeholder_pump(pump_id),
        "period_start": str(lp.to_utc(start)),
        "period_stop": str(lp.to_utc(stop)),
        "n_bins_in_period": int(len(binned)),
        "n_bins": int(len(complete)),
        "min_bins": int(min_bins),
        "wai_components": list(lp.WAI_COMPONENTS_DEFAULT),
        "psi_components": list(lp.PSI_COMPONENTS_DEFAULT),
        "units": {"vibration": fm.UNITS["vibration"], "current": fm.UNITS["current"],
                  "temperature": fm.UNITS["temperature"], "turbidity": fm.UNITS["turbidity"],
                  "tds": fm.UNITS["tds"], "pH_dev": "pH units"},
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stats": {k: {"mean": float(complete[k].mean()), "std": float(complete[k].std())}
                  for k in STAT_INPUTS},
    }


def fetch_period(read_fn, start, stop):
    """Read [start, stop) from both measurements in 1-day chunks. read_fn(measurement, start, stop)."""
    parts = {cfg.MEASUREMENT_MECH: [], cfg.MEASUREMENT_WATER: []}
    cur = start
    while cur < stop:
        nxt = min(cur + CHUNK, stop)
        for m in parts:
            df = read_fn(m, cur, nxt)
            if df is not None and not df.empty:
                parts[m].append(df)
        cur = nxt
    return {m: (pd.concat(p).sort_index() if p else pd.DataFrame()) for m, p in parts.items()}


def build(read_fn, start, stop, pump_id, site, min_bins):
    start, stop = lp.to_utc(start).floor("5min"), lp.to_utc(stop).floor("5min")
    if stop <= start:
        raise ValueError("--stop must be after --start")
    raw = fetch_period(read_fn, start - lp.SHIFT, stop + lp.SHIFT)     # margin for the -30 s message shift
    binned = lp.bin_frame(raw[cfg.MEASUREMENT_MECH], raw[cfg.MEASUREMENT_WATER], start, stop, ffill=False)
    return compute_baseline(binned, start, stop, pump_id, site, min_bins)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", required=True, help="start of the healthy period (UTC)")
    p.add_argument("--stop", required=True, help="end of the healthy period (UTC)")
    p.add_argument("--min-bins", type=int, default=DEFAULT_MIN_BINS,
                   help=f"minimum usable 5-min bins (default {DEFAULT_MIN_BINS} = 14 days)")
    p.add_argument("--out", default=str(cfg.BASELINE_FILE_REAL))
    p.add_argument("--overwrite", action="store_true", help="replace an existing baseline file")
    args = p.parse_args(argv)

    out = Path(args.out)
    if out.name == "baseline_stats.json":
        sys.exit("Refusing: data/baseline_stats.json is the synthetic baseline and is never written here.")
    if out.exists() and not args.overwrite:
        sys.exit(f"{out} already exists. Re-run with --overwrite to replace it.")

    cfg.require_token(cfg.TOKEN_READ, "read-only token for the raw bucket")
    import influx_v2_io as io
    client = io.get_client()
    ok, msg = io.health_check(client)
    if not ok:
        sys.exit(msg)

    def read_fn(measurement, a, b):
        return io.read_measurement(measurement, a, b, cfg.get_pump_id(), cfg.get_site(), client=client)

    pump_id, site = cfg.get_pump_id(), cfg.get_site()
    if cfg.is_placeholder_pump(pump_id):
        print("WARNING: pump_id is the placeholder 'test'. This baseline is not for real use.")
    try:
        result = build(read_fn, args.start, args.stop, pump_id, site, args.min_bins)
    except BaselineTooSmall as e:
        sys.exit(str(e))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    print(f"Baseline written to {out}  ({result['n_bins']} bins, fv={result['fv']}, pump_id={pump_id})")
    for k, s in result["stats"].items():
        print(f"  {k:<12}{s['mean']:>14.4f}{s['std']:>14.4f}")


if __name__ == "__main__":
    main()
