"""Build the model-input table for step 2 (local file, not for the public repo).

Rows    : main-period messages that passed all vibration checks (use_vibration).
Columns : time, split, and vibration features that do NOT depend on which axis is
          called X, Y or Z.

Why these features:
  * For each feature measured on every axis, the three values are sorted
    (largest, middle, smallest). Sorting gives the same result for any axis order.
  * Total features add the three axes together, which is also independent of order.
  * Left out: mean, rms, rss, ss, shape_factor, impulse_factor, crest_factor.
    The firmware computes all of these from the raw signal, which still contains
    gravity (about 0.83 g on one axis). Gravity depends on how the sensor is
    mounted and drifts slowly over the weeks (see CLEANING_METHOD.md), not on the
    pump. In quiet windows shape factor is about 1.0 because gravity dominates.
    variance only repeats std.
  * Kept: std, skewness, kurtosis and the three band energies. The firmware removes
    the mean before these are calculated (std, skewness, kurtosis use (x - mean);
    the band energies use a mean-removed signal).
  * Temperature, AE, current and microphone are left out (see settings_v2.json).
"""
import numpy as np
import pandas as pd

from common import AXES, FLAGGED_V2_FILE, MODEL_TABLE_V2_FILE

SORTED_FEATURES = ["std", "skewness", "kurtosis",
                   "band_low_energy", "band_mid_energy", "band_high_energy"]
TOTAL_FEATURES = {"total_std": "std", "total_band_low": "band_low_energy",
                  "total_band_mid": "band_mid_energy", "total_band_high": "band_high_energy"}


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for feature in SORTED_FEATURES:
        values = np.sort(df[[f"accel_{a}_{feature}" for a in AXES]].to_numpy(), axis=1)
        out[f"{feature}_min"], out[f"{feature}_mid"], out[f"{feature}_max"] = values.T
    out["total_std"] = np.sqrt(sum(df[f"accel_{a}_std"] ** 2 for a in AXES))
    for name, feature in TOTAL_FEATURES.items():
        if name != "total_std":
            out[name] = sum(df[f"accel_{a}_{feature}"] for a in AXES)
    return out


def self_test(df: pd.DataFrame) -> None:
    """Swapping the axis columns must not change any feature."""
    sample = df.head(500)
    swapped = sample.copy()
    for column in [c[len("accel_x_"):] for c in df.columns if c.startswith("accel_x_")]:
        swapped[f"accel_x_{column}"] = sample[f"accel_y_{column}"]
        swapped[f"accel_y_{column}"] = sample[f"accel_z_{column}"]
        swapped[f"accel_z_{column}"] = sample[f"accel_x_{column}"]
    pd.testing.assert_frame_equal(build_features(sample), build_features(swapped))


def main() -> None:
    df = pd.read_csv(FLAGGED_V2_FILE, index_col="time_utc", keep_default_na=False,
                     na_values=[""], dtype={"split": "string"})
    passed = df[df["use_vibration"]]
    self_test(passed)
    table = build_features(passed)
    assert table.notna().all().all(), "unexpected missing values in model table"
    assert np.isfinite(table.to_numpy()).all(), "unexpected infinite values"
    table.insert(0, "split", passed["split"])
    table.to_csv(MODEL_TABLE_V2_FILE)
    print(f"Axis-swap self-test passed.")
    print(f"Model table rows : {len(table):,}  features: {table.shape[1] - 1}")
    print(table["split"].value_counts().to_string())
    print(f"Saved            : {MODEL_TABLE_V2_FILE}")


if __name__ == "__main__":
    main()
