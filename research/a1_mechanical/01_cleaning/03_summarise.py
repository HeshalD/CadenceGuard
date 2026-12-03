"""Write a summary of counts (no individual readings) to results/summary.md."""
import json

import pandas as pd

from common import FLAGGED_FILE, RESULTS, load_settings

TEMP_FLAGS = {
    "temp_missing": "Missing",
    "temp_sensor_limit": "Sensor limit or power-on value",
    "temp_outside_plausible": "Outside plausible range",
    "temp_jump": "Jump from previous readings",
}
VIB_FLAGS = {
    "vib_missing": "Missing",
    "vib_repeated": "Repeated feature set",
    "vib_spike": "Extreme spike",
    "vib_bad_gravity": "Gravity outside range",
}
REVIEW_FLAGS = {
    "vib_review_low": "Very low vibration",
    "vib_review_high": "Very high vibration",
}


def table(df: pd.DataFrame, names: dict) -> list:
    lines = ["| Check | Messages | Share |", "|---|---:|---:|"]
    for column, label in names.items():
        count = int(df[column].sum())
        lines.append(f"| {label} | {count:,} | {count / len(df):.1%} |")
    return lines


def main() -> None:
    settings = load_settings()
    df = pd.read_csv(FLAGGED_FILE, index_col="time_utc")
    main_df = df[df["in_main_period"]]
    n = len(main_df)

    def total(column):
        count = int(main_df[column].sum())
        return f"{count:,} ({count / n:.1%})"

    both = main_df["use_vibration"] & main_df["use_temperature"]
    out = [
        "# Step 1: cleaning summary",
        "",
        f"- All messages: {len(df):,}",
        f"- Main period (from {settings['main_period_start_local']} local): {n:,}",
        f"- Earlier messages, kept but not used: {len(df) - n:,}",
        "",
        "All figures below are for the main period.",
        "One message can fail several checks, so rows do not add up to the totals.",
        "",
        "## Temperature: reject checks",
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
        "",
        "Passing does not prove a reading is correct. It means these checks found no problem.",
        "",
        "## Settings used",
        "The limits are project assumptions chosen after looking at this export.",
        "```json",
        json.dumps(settings, indent=2),
        "```",
        "",
    ]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")

    # Per-day counts help to choose the train and test periods in step 2.
    local = pd.to_datetime(df.index, format="ISO8601", utc=True) + pd.Timedelta(
        hours=settings["local_utc_offset_hours"]
    )
    daily = (
        df.assign(day=local.date)[df["in_main_period"].to_numpy()]
        .groupby("day")
        .agg(
            messages=("in_main_period", "size"),
            vibration_passed=("use_vibration", "sum"),
            temperature_passed=("use_temperature", "sum"),
        )
    )
    rows = ["# Passed messages per day", "",
            "| Day (local) | Messages | Vibration | Temperature |", "|---|---:|---:|---:|"]
    rows += [
        f"| {day} | {r.messages:,} | {r.vibration_passed:,} | {r.temperature_passed:,} |"
        for day, r in daily.iterrows()
    ]
    (RESULTS / "daily.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

    print("\n".join(out[: out.index("## Settings used")]))
    print(f"Saved reports in {RESULTS}")


if __name__ == "__main__":
    main()
