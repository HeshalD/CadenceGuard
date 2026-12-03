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


def gravity_reference_median(df, quiet_std_below_g, window, min_reference_messages):
    """For every message: median gravity of the quiet reference messages in the
    window BEFORE it (the message itself and anything later are never used).

    Reference messages are present, not repeats and quiet (largest axis std below
    the cut-off), because only there is the mean clearly just gravity. NaN means
    fewer than `min_reference_messages` reference messages in the window.
    """
    is_ref = ~df["vib_missing"] & ~df["vib_repeated"] & (largest_axis_std(df) < quiet_std_below_g)
    reference = df["vib_gravity_g"].where(is_ref)
    median = reference.rolling(window, closed="left", min_periods=min_reference_messages).median()
    return median, is_ref


def gravity_tolerance(df, median, is_ref, percentile):
    """Allowed distance from the tracked median, from the TRAINING period only:
    the given percentile of |gravity - tracked median| over training reference
    messages that have a tracked median."""
    train = (df["split"] == "train") & is_ref & median.notna()
    gap = (df.loc[train, "vib_gravity_g"] - median[train]).abs()
    return float(gap.quantile(percentile / 100)), int(train.sum())
