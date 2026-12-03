"""Cleaning rules v2. Nothing is deleted or changed.

Change 1: a high-kurtosis (spiky) window is REVIEW only. A real bearing fault
          can also raise kurtosis, so rejecting on it could remove the signal
          we want to detect.
Change 2: for repeated feature sets the FIRST message is kept and only later
          copies are rejected. "Repeat" means an EARLIER message has exactly the
          same values, so no future data is used.
Change 3: model features do not depend on which axis is called X, Y or Z
          (see 06_model_table_v2.py).
Change 4: the gravity check is not a typed-in range. A message is accepted if its
          gravity is close to the median gravity of quiet messages in the previous
          24 hours (earlier messages only), so slow drift is followed. "Close" is
          the 99.5th percentile of the gaps seen in the TRAINING days. Messages
          with too little earlier reference data are rejected. Values are saved
          to results/derived_v2.json.
Change 5: model inputs are vibration only (see settings_v2.json "model_inputs").

All other rules are the same as v1.
"""
import json

import numpy as np
import pandas as pd

from common import (AXES, DERIVED_V2_FILE, FLAGGED_V2_FILE, RESULTS, WIDE_FILE,
                    gravity_reference_median, gravity_tolerance, largest_axis_std,
                    load_settings)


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
    usable = temp.where(~(df["temp_sensor_limit"] | df["temp_outside_plausible"]))
    previous_median = usable.rolling(
        cfg["jump_window"], min_periods=cfg["jump_min_neighbours"], closed="left"
    ).median()
    df["temp_jump"] = (usable - previous_median).abs() > cfg["jump_threshold_c"]


def assign_split(df: pd.DataFrame, cfg: dict, offset_hours: float) -> list:
    """Split the main period by whole local calendar days, in time order.

    train = first floor(train_fraction x D) days, tune = next floor(tune_fraction
    x D) days, test = all remaining days (D = days that have at least one message).
    Returns the list of (split, first day, last day, days).
    """
    local_day = (df.index + pd.Timedelta(hours=offset_hours)).normalize().tz_localize(None)
    days = sorted(local_day[df["in_main_period"].to_numpy()].unique())
    n_train = int(np.floor(cfg["train_fraction"] * len(days)))
    n_tune = int(np.floor(cfg["tune_fraction"] * len(days)))
    names = {}
    for i, day in enumerate(days):
        names[day] = "train" if i < n_train else "tune" if i < n_train + n_tune else "test"
    df["split"] = [names.get(d, "") for d in local_day]
    df.loc[~df["in_main_period"], "split"] = ""
    out = []
    for name in ("train", "tune", "test"):
        d = [day for day in days if names[day] == name]
        out.append({"split": name, "first_day": str(d[0].date()),
                    "last_day": str(d[-1].date()), "days": len(d)})
    return out


def flag_vibration(df: pd.DataFrame, cfg: dict) -> dict:
    columns = sorted(c for c in df.columns if c.startswith("accel_"))
    present = df[columns].notna().all(axis=1)
    df["vib_missing"] = ~present

    # All accelerometer features exactly equal to an EARLIER message.
    # vib_repeated     : first copy not flagged (used for rejection).
    # vib_repeated_any : every copy (the v1 rule), kept only for comparison.
    assert df.index.is_monotonic_increasing, "messages must be sorted by time"
    df["vib_repeated"] = False
    df.loc[present, "vib_repeated"] = df.loc[present, columns].duplicated(keep="first")
    df["vib_repeated_any"] = False
    df.loc[present, "vib_repeated_any"] = df.loc[present, columns].duplicated(keep=False)

    kurtosis = df[[f"accel_{a}_kurtosis" for a in AXES]].max(axis=1)
    df["vib_review_spike"] = present & (kurtosis > cfg["review_kurtosis_above"])

    gravity = np.sqrt(sum(df[f"accel_{a}_mean"] ** 2 for a in AXES))
    df["vib_gravity_g"] = gravity

    ref = cfg["gravity_reference"]
    median, is_ref = gravity_reference_median(
        df, ref["quiet_std_below_g"], ref["tracking_window"], ref["min_reference_messages"]
    )
    tolerance, n_train = gravity_tolerance(df, median, is_ref, ref["tolerance_percentile"])
    df["vib_gravity_ref_g"] = median
    df["vib_gravity_no_reference"] = present & median.isna()
    df["vib_bad_gravity"] = present & (
        median.isna() | ((gravity - median).abs() > tolerance)
    )

    largest_std = largest_axis_std(df)
    df["vib_review_low"] = present & (largest_std < cfg["review_low_std_below_g"])
    df["vib_review_high"] = present & (largest_std > cfg["review_high_std_above_g"])
    return {"gravity_tolerance_g": tolerance, "gravity_tolerance_training_messages": n_train}


def main() -> None:
    settings = load_settings("settings_v2.json")
    df = pd.read_csv(WIDE_FILE, index_col="time_utc")
    df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
    df = df.sort_index()
    original_columns = list(df.columns)
    original = df.copy()

    local = df.index + pd.Timedelta(hours=settings["local_utc_offset_hours"])
    start = pd.Timestamp(settings["main_period_start_local"], tz="UTC")
    df["in_main_period"] = local >= start

    split_info = assign_split(df, settings["split"], settings["local_utc_offset_hours"])
    flag_temperature(df, settings["temperature"])
    derived = flag_vibration(df, settings["vibration"])
    derived["split"] = split_info

    df["temp_reject"] = df[
        ["temp_missing", "temp_sensor_limit", "temp_outside_plausible", "temp_jump"]
    ].any(axis=1)
    df["vib_reject"] = df[["vib_missing", "vib_repeated", "vib_bad_gravity"]].any(axis=1)
    df["use_vibration"] = df["in_main_period"] & ~df["vib_reject"]
    df["use_temperature"] = df["in_main_period"] & ~df["temp_reject"]

    pd.testing.assert_frame_equal(df[original_columns], original)

    df.to_csv(FLAGGED_V2_FILE)
    RESULTS.mkdir(exist_ok=True)
    DERIVED_V2_FILE.write_text(json.dumps(derived, indent=2) + "\n", encoding="utf-8")
    print(f"Messages flagged : {len(df):,}")
    print(f"Splits           : {split_info}")
    print(f"Gravity tolerance: +/- {derived['gravity_tolerance_g']:.4f} g around the "
          f"previous-24h median (from {derived['gravity_tolerance_training_messages']:,} training messages)")
    print(f"Saved            : {FLAGGED_V2_FILE}")


if __name__ == "__main__":
    main()
