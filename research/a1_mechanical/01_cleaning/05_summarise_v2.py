"""Write a summary of counts (no individual readings) to results/summary_v2.md."""
import json

import pandas as pd

from common import (DERIVED_V2_FILE, FLAGGED_FILE, FLAGGED_V2_FILE, RESULTS,
                    gravity_range, largest_axis_std, load_settings)

TEMP_FLAGS = {
    "temp_missing": "Missing",
    "temp_sensor_limit": "Sensor limit or power-on value",
    "temp_outside_plausible": "Outside plausible range",
    "temp_jump": "Jump from previous readings",
}
VIB_FLAGS = {
    "vib_missing": "Missing",
    "vib_repeated": "Repeat of an earlier message (first copy kept)",
    "vib_bad_gravity": "Gravity outside range calculated from training data",
}
REVIEW_FLAGS = {
    "vib_review_spike": "Spiky window (kurtosis above review level)",
    "vib_review_low": "Very low vibration",
    "vib_review_high": "Very high vibration",
}


def table(df: pd.DataFrame, names: dict) -> list:
    lines = ["| Check | Messages | Share |", "|---|---:|---:|"]
    for column, label in names.items():
        count = int(df[column].sum())
        lines.append(f"| {label} | {count:,} | {count / len(df):.1%} |")
    return lines


def compare(main_df: pd.DataFrame) -> list:
    v1 = pd.read_csv(FLAGGED_FILE, index_col="time_utc").loc[main_df.index]
    gained = main_df["use_vibration"] & ~v1["use_vibration"]
    lost = ~main_df["use_vibration"] & v1["use_vibration"]
    return [
        f"- Passed vibration in v1: {int(v1['use_vibration'].sum()):,}",
        f"- Passed vibration in v2: {int(main_df['use_vibration'].sum()):,}",
        f"- Newly passing in v2: {int(gained.sum()):,}",
        f"- Passing in v1 but not in v2: {int(lost.sum()):,}",
        f"  (v1 used a hand-set gravity range of 0.75 to 0.92 g, v2 uses the calculated one)",
    ]


def per_split(main_df: pd.DataFrame, derived: dict) -> list:
    ref = main_df[~main_df["vib_missing"] & ~main_df["vib_repeated"]]
    quiet = ref[largest_axis_std(ref) < 0.05]
    lines = ["| Split | Days | Messages | Passed vibration | Passed share | "
             "Median gravity, quiet messages (g) |", "|---|---:|---:|---:|---:|---:|"]
    for item in derived["split"]:
        rows = main_df[main_df["split"] == item["split"]]
        g = quiet[quiet["split"] == item["split"]]["vib_gravity_g"].median()
        p = int(rows["use_vibration"].sum())
        lines.append(f"| {item['split']} ({item['first_day']} to {item['last_day']}) | "
                     f"{item['days']} | {len(rows):,} | {p:,} | {p / len(rows):.1%} | {g:.4f} |")
    return lines


def sensitivity(main_df: pd.DataFrame, settings: dict) -> list:
    train = main_df[main_df["split"] == "train"]
    base = settings["vibration"]["gravity_reference"]
    other = ~main_df["vib_missing"] & ~main_df["vib_repeated"]
    lines = ["| Quiet cut-off (g) | Percentiles | Range (g) | Passed vibration |",
             "|---:|---|---|---:|"]
    for quiet in (0.02, base["quiet_std_below_g"], 0.1):
        for lo, hi in ((0.1, 99.9), (base["lower_percentile"], base["upper_percentile"]), (2.5, 97.5)):
            low, high, _ = gravity_range(train, quiet, lo, hi)
            ok = other & (main_df["vib_gravity_g"] >= low) & (main_df["vib_gravity_g"] <= high)
            mark = " (used)" if (quiet, lo, hi) == (base["quiet_std_below_g"], base["lower_percentile"], base["upper_percentile"]) else ""
            lines.append(f"| {quiet}{mark} | {lo} to {hi} | {low:.4f} to {high:.4f} | {int(ok.sum()):,} |")
    return lines


def main() -> None:
    settings = load_settings("settings_v2.json")
    derived = json.loads(DERIVED_V2_FILE.read_text(encoding="utf-8"))
    df = pd.read_csv(FLAGGED_V2_FILE, index_col="time_utc", keep_default_na=False,
                     na_values=[""], dtype={"split": "string"})
    df["split"] = df["split"].fillna("")
    main_df = df[df["in_main_period"]]
    n = len(main_df)

    def total(column):
        count = int(main_df[column].sum())
        return f"{count:,} ({count / n:.1%})"

    both = main_df["use_vibration"] & main_df["use_temperature"]
    passed = main_df[main_df["use_vibration"]]
    out = [
        "# Step 1b: cleaning summary, rules v2 (changes 1 to 5)",
        "",
        f"- All messages: {len(df):,}",
        f"- Main period (from {settings['main_period_start_local']} local): {n:,}",
        f"- Earlier messages, kept but not used: {len(df) - n:,}",
        "",
        "All figures below are for the main period.",
        "One message can fail several checks, so rows do not add up to the totals.",
        "",
        "## Temperature: reject checks (temperature is not a model input in v2)",
        *table(main_df, TEMP_FLAGS),
        "",
        "## Vibration: reject checks",
        *table(main_df, VIB_FLAGS),
        "",
        "## Vibration: review only (not rejected on this alone)",
        *table(main_df, REVIEW_FLAGS),
        "",
        "## Passed the checks",
        f"- Vibration: {total('use_vibration')}",
        f"- Temperature: {total('use_temperature')}",
        f"- Both: {int(both.sum()):,} ({both.mean():.1%})",
        f"- Passed vibration AND flagged spiky: {int(passed['vib_review_spike'].sum()):,}",
        f"- Passed vibration AND very high vibration: {int(passed['vib_review_high'].sum()):,}",
        f"- Passed vibration AND very low vibration: {int(passed['vib_review_low'].sum()):,}",
        "",
        "Passing does not prove a reading is correct. It means these checks found no problem.",
        "",
        "## Gravity range (calculated from the training period only)",
        f"- Accepted range: {derived['gravity_low_g']:.4f} to {derived['gravity_high_g']:.4f} g",
        f"- Reference messages used: {derived['gravity_reference_messages']:,}",
        "",
        "## Train, tune and test split (whole local days, in time order)",
        *per_split(main_df, derived),
        "",
        "## Sensitivity of the gravity range to its two chosen settings",
        "Counts messages that are not missing and not repeats and have gravity inside the range.",
        *sensitivity(main_df, settings),
        "",
        "## Change from v1",
        *compare(main_df),
        "",
        "## Settings used",
        "The settings are project choices made after looking at this export.",
        "```json",
        json.dumps(settings, indent=2),
        "```",
        "",
    ]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary_v2.md").write_text("\n".join(out), encoding="utf-8")

    local = pd.to_datetime(df.index, format="ISO8601", utc=True) + pd.Timedelta(
        hours=settings["local_utc_offset_hours"]
    )
    daily = (
        df.assign(day=local.date)[df["in_main_period"].to_numpy()]
        .groupby("day")
        .agg(messages=("in_main_period", "size"),
             vibration_passed=("use_vibration", "sum"),
             temperature_passed=("use_temperature", "sum"),
             split=("split", "first"))
    )
    rows = ["# Passed messages per day (v2)", "",
            "| Day (local) | Split | Messages | Vibration | Temperature |", "|---|---|---:|---:|---:|"]
    rows += [f"| {day} | {r.split} | {r.messages:,} | {r.vibration_passed:,} | {r.temperature_passed:,} |"
             for day, r in daily.iterrows()]
    (RESULTS / "daily_v2.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

    print("\n".join(out[: out.index("## Settings used")]))
    print(f"Saved reports in {RESULTS}")


if __name__ == "__main__":
    main()
