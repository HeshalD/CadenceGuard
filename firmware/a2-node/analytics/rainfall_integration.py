from pathlib import Path

import pandas as pd

import rainfall_store as store

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = BASE_DIR / "data" / "cleaned_sensor_data.csv"
OUTPUT_FILE = BASE_DIR / "data" / "rainfall_analysis.csv"

# The sensor dataset is expected to contain one record every five minutes.
INTERVAL_MINUTES = 5

# Rainfall history windows, in hours. Rainfall is hourly, so shorter
# windows would not contain any extra information.
RAINFALL_WINDOWS_HOURS = [1, 3, 6, 24]

# Future horizons for measuring subsequent turbidity change, in minutes.
FUTURE_HORIZONS = [5, 15, 30, 60]


def hourly_rainfall_features(weather):
    """Rolling rainfall totals on an unbroken hourly grid.

    The row stamped T holds rain for the hour ending at T, so a window ending
    at T is complete at T. A window with any missing hour is NaN.
    """
    hourly = store.complete_hourly(weather)[
        ["timestamp", store.RAIN_COLUMN]
    ].copy()

    for hours in RAINFALL_WINDOWS_HOURS:
        hourly[f"rainfall_total_previous_{hours}h"] = (
            hourly[store.RAIN_COLUMN]
            .rolling(window=hours, min_periods=hours)
            .sum()
        )

    hourly["available_at"] = hourly["timestamp"]
    return hourly.drop(columns=["timestamp", store.RAIN_COLUMN])


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df = df.sort_values("timestamp").reset_index(drop=True)

    required = ["timestamp", "turbidity_ntu"]

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    df["turbidity_ntu"] = pd.to_numeric(
        df["turbidity_ntu"], errors="coerce"
    )

    # Validate timestamps before calculating row-based time windows.
    if df["timestamp"].isna().any():
        raise ValueError(
            "Invalid timestamps detected. Correct them before analysis."
        )

    if df["timestamp"].duplicated().any():
        raise ValueError(
            "Duplicate timestamps detected. Resolve them before analysis."
        )

    differences = df["timestamp"].diff().dropna()
    expected_interval = pd.Timedelta(
        minutes=INTERVAL_MINUTES
    )

    if not differences.empty:
        if not (differences == expected_interval).all():
            raise ValueError(
                "Irregular timestamps detected. "
                "Resample the data or handle missing intervals "
                "before using row-based windows."
            )

    # --------------------------------------------------
    # 1. Previous rainfall totals (hourly)
    # --------------------------------------------------
    # Each sensor record gets the totals ending at the latest completed
    # rainfall hour, so no rain from the future is used. Records whose
    # latest completed hour is missing get no rainfall values.

    rainfall = hourly_rainfall_features(store.load_store())

    # merge_asof needs both keys to have the same datetime type.
    rainfall["available_at"] = rainfall["available_at"].astype(
        df["timestamp"].dtype
    )

    df = pd.merge_asof(
        df,
        rainfall.sort_values("available_at"),
        left_on="timestamp",
        right_on="available_at",
        direction="backward",
        tolerance=pd.Timedelta(hours=1),
    )

    rainfall_columns = [
        f"rainfall_total_previous_{h}h" for h in RAINFALL_WINDOWS_HOURS
    ]

    df["weather_match"] = df[rainfall_columns[0]].notna()

    # --------------------------------------------------
    # 2. Historical turbidity change
    # --------------------------------------------------

    df["turbidity_change_5m"] = (
        df["turbidity_ntu"].diff()
    )

    # --------------------------------------------------
    # 3. Future turbidity changes
    # --------------------------------------------------
    # These are retrospective analysis targets.
    # Do not use them as features for real-time predictions.

    for horizon_minutes in FUTURE_HORIZONS:
        intervals = horizon_minutes // INTERVAL_MINUTES

        column = (
            f"turbidity_change_next_{horizon_minutes}m"
        )

        df[column] = (
            df["turbidity_ntu"].shift(-intervals)
            - df["turbidity_ntu"]
        )

    # --------------------------------------------------
    # 4. Rainfall versus subsequent turbidity change
    # --------------------------------------------------
    # Compare each rainfall history window against each
    # future turbidity-change horizon.
    #
    # This is exploratory correlation analysis, not proof
    # of causation or evidence of pump degradation.

    correlations = []

    for hours in RAINFALL_WINDOWS_HOURS:
        rainfall_column = (
            f"rainfall_total_previous_{hours}h"
        )

        for horizon in FUTURE_HORIZONS:
            target_column = (
                f"turbidity_change_next_{horizon}m"
            )

            valid = df[
                [rainfall_column, target_column]
            ].dropna()

            if (
                len(valid) >= 3
                and valid[rainfall_column].nunique() > 1
                and valid[target_column].nunique() > 1
            ):
                correlation = valid[
                    rainfall_column
                ].corr(valid[target_column])
            else:
                correlation = float("nan")

            correlations.append({
                "rainfall_window_hours": hours,
                "future_horizon_minutes": horizon,
                "paired_records": len(valid),
                "correlation": correlation,
            })

    # Save the aligned dataset and all derived columns.
    df.to_csv(OUTPUT_FILE, index=False)

    print("Rainfall integration test completed.")
    print(f"Records: {len(df)}")
    print(
        "Records with matched weather:",
        int(df["weather_match"].sum()),
    )
    print(f"Output: {OUTPUT_FILE}")

    print("\nRainfall and subsequent turbidity-change correlations:")
    print(
        pd.DataFrame(correlations).to_string(index=False)
    )

    print(
        "\nIMPORTANT: Interpret results according to the data source. "
        "If the sensor data is synthetic, the results only test the code. "
        "Rainfall is hourly model data for approximate coordinates, not a "
        "rain gauge reading. If rainfall or sensor measurements are "
        "missing, the affected comparisons may have fewer usable records."
    )


if __name__ == "__main__":
    main()
