"""Shared paths and settings for the cleaning scripts."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
PROCESSED = DATA / "processed"
RESULTS = HERE / "results"

WIDE_FILE = PROCESSED / "a1_wide.csv.gz"
FLAGGED_FILE = PROCESSED / "a1_flagged.csv.gz"
FLAGGED_V2_FILE = PROCESSED / "a1_flagged_v2.csv.gz"
MODEL_TABLE_V2_FILE = PROCESSED / "a1_model_table_v2.csv.gz"
DERIVED_V2_FILE = RESULTS / "derived_v2.json"


def load_settings(name: str = "settings.json") -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


AXES = ("x", "y", "z")


def largest_axis_std(df):
    """Largest of the three per-axis standard deviations (g)."""
    return df[[f"accel_{a}_std" for a in AXES]].max(axis=1)


def gravity_range(df, quiet_std_below_g, lower_percentile, upper_percentile):
    """Accepted range for the length of the mean acceleration vector.

    `df` must already be limited to the TRAINING period. Only messages that are
    present, not repeats and quiet (largest axis std below the cut-off) are
    used, because only there is the mean clearly just gravity.
    Returns (low, high, number_of_reference_messages).
    """
    ref = df[~df["vib_missing"] & ~df["vib_repeated"]]
    ref = ref[largest_axis_std(ref) < quiet_std_below_g]
    low, high = ref["vib_gravity_g"].quantile(
        [lower_percentile / 100, upper_percentile / 100]
    )
    return float(low), float(high), int(len(ref))
