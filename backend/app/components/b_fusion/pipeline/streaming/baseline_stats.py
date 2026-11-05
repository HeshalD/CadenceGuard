"""
baseline_stats.py

Computes the mean/std of each sensor over a fixed HEALTHY BASELINE PERIOD
(the first BASELINE_DAYS of fused_dataset.csv) and saves them to
baseline_stats.json.

Why: in a streaming pipeline the WAI / PSI z-scores must use FIXED
reference values. If they used the mean/std of "all data so far", old
scores would change every time new rows arrive.

Run:  python baseline_stats.py   (after fuse_datasets.py)
"""

from paths import DATA

import json
import pandas as pd

FUSED_CSV = DATA / "fused_dataset.csv"
OUTPUT_JSON = DATA / "baseline_stats.json"
BASELINE_DAYS = 14

# pH is scored as distance from neutral (7.0), same as feature_engineering.py
STAT_COLUMNS = ["vibration", "temperature", "current",
                "pH_dev", "turbidity", "conductivity"]


def main():
    df = pd.read_csv(FUSED_CSV, index_col="timestamp", parse_dates=True)

    start = df.index.min()
    end = start + pd.Timedelta(days=BASELINE_DAYS)
    baseline = df[df.index < end].copy()
    baseline["pH_dev"] = (baseline["pH"] - 7.0).abs()

    stats = {
        col: {"mean": float(baseline[col].mean()), "std": float(baseline[col].std())}
        for col in STAT_COLUMNS
    }

    result = {
        "baseline_start": str(start),
        "baseline_end": str(end),
        "baseline_days": BASELINE_DAYS,
        "n_rows": int(len(baseline)),
        "stats": stats,
    }

    with open(OUTPUT_JSON, "w") as f:
        json.dump(result, f, indent=2)

    print(f"Baseline period: {start} -> {end}  ({len(baseline)} rows)")
    print(f"\n{'column':<14}{'mean':>12}{'std':>12}")
    for col, s in stats.items():
        print(f"{col:<14}{s['mean']:>12.4f}{s['std']:>12.4f}")
    print(f"\nSaved to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()