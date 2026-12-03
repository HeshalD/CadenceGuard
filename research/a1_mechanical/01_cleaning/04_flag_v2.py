"""Cleaning rules v2. Nothing is deleted or changed.

Change 1 of 5: a high-kurtosis (spiky) window is now REVIEW only. A real
bearing fault can also raise kurtosis, so rejecting on it could remove the
signal we want to detect.

Change 2 of 5: for repeated feature sets, the FIRST message is kept and only
later copies are rejected. A message counts as a repeat only if an EARLIER
message has exactly the same values, so no future data is used.

All other rules are the same as v1.

Two kinds of flag:
  reject : the reading is not used for model work
  review : unusual, but it could be real, so it is NOT rejected on this alone
"""
import numpy as np
import pandas as pd

from common import FLAGGED_V2_FILE, WIDE_FILE, load_settings

AXES = ("x", "y", "z")


def flag_temperature(df: pd.DataFrame, cfg: dict) -> None:
    temp = df["temp_c"]
    df["temp_missing"] = temp.isna()
    df["temp_sensor_limit"] = (
        (temp <= cfg["sensor_limit_low_c"])
        | (temp >= cfg["sensor_limit_high_c"])
        | (temp == cfg["power_on_value_c"])
    )
    df["temp_outside_plausible"] = (
        (temp < cfg["plausible_min_c"]) | (temp > cfg["plausible_max_c"])
    )

    # Compare each reading with the median of the PREVIOUS few minutes only,
    # so no future reading is used. Rejected values do not enter the median.
    usable = temp.where(~(df["temp_sensor_limit"] | df["temp_outside_plausible"]))
    previous_median = usable.rolling(
        cfg["jump_window"], min_periods=cfg["jump_min_neighbours"], closed="left"
    ).median()
    df["temp_jump"] = (usable - previous_median).abs() > cfg["jump_threshold_c"]


def flag_vibration(df: pd.DataFrame, cfg: dict) -> None:
    columns = sorted(c for c in df.columns if c.startswith("accel_"))
    present = df[columns].notna().all(axis=1)
    df["vib_missing"] = ~present

    # All accelerometer features exactly equal to another message.
    # Real sensor noise makes this very unlikely.
    # vib_repeated      : an EARLIER message has exactly the same values
    #                     (the first copy is NOT flagged). Used for rejection.
    # vib_repeated_any  : every copy including the first (the v1 rule). Kept only
    #                     so the two rules can be compared.
    # The data must be in time order for "earlier" to be correct.
    assert df.index.is_monotonic_increasing, "messages must be sorted by time"
    df["vib_repeated"] = False
    df.loc[present, "vib_repeated"] = df.loc[present, columns].duplicated(keep="first")
    df["vib_repeated_any"] = False
    df.loc[present, "vib_repeated_any"] = df.loc[present, columns].duplicated(keep=False)

    kurtosis = df[[f"accel_{a}_kurtosis" for a in AXES]].max(axis=1)
    df["vib_review_spike"] = present & (kurtosis > cfg["review_kurtosis_above"])

    # Length of the average acceleration vector (mostly gravity).
    gravity = np.sqrt(sum(df[f"accel_{a}_mean"] ** 2 for a in AXES))
    df["vib_gravity_g"] = gravity
    df["vib_bad_gravity"] = present & (
        (gravity < cfg["gravity_min_g"]) | (gravity > cfg["gravity_max_g"])
    )

    largest_std = df[[f"accel_{a}_std" for a in AXES]].max(axis=1)
    df["vib_review_low"] = present & (largest_std < cfg["review_low_std_below_g"])
    df["vib_review_high"] = present & (largest_std > cfg["review_high_std_above_g"])


def main() -> None:
    settings = load_settings("settings_v2.json")
    df = pd.read_csv(WIDE_FILE, index_col="time_utc")
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    df = df.sort_index()
    original_columns = list(df.columns)
    original = df.copy()

    flag_temperature(df, settings["temperature"])
    flag_vibration(df, settings["vibration"])

    local = df.index + pd.Timedelta(hours=settings["local_utc_offset_hours"])
    start = pd.Timestamp(settings["main_period_start_local"], tz="UTC")
    df["in_main_period"] = local >= start

    df["temp_reject"] = df[
        ["temp_missing", "temp_sensor_limit", "temp_outside_plausible", "temp_jump"]
    ].any(axis=1)
    df["vib_reject"] = df[
        ["vib_missing", "vib_repeated", "vib_bad_gravity"]
    ].any(axis=1)

    df["use_vibration"] = df["in_main_period"] & ~df["vib_reject"]
    df["use_temperature"] = df["in_main_period"] & ~df["temp_reject"]

    # Safety check: the measurements must be exactly as they were.
    pd.testing.assert_frame_equal(df[original_columns], original)

    df.to_csv(FLAGGED_V2_FILE)
    print(f"Messages flagged : {len(df):,}")
    print(f"Saved            : {FLAGGED_V2_FILE}")


if __name__ == "__main__":
    main()
