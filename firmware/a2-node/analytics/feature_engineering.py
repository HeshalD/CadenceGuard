"""Engineered features: sensor features and rainfall features.

Sensor features (7 per sensor, 4 sensors = 28), computed on five-minute records:
    <sensor>_lag_1, _lag_2, _lag_3      previous 5, 10 and 15 minute values
    <sensor>_rolling_mean_30m           mean of the last six records
    <sensor>_rolling_std_30m            std of the last six records
    <sensor>_change_5m                  change since the previous record
    <sensor>_rate_of_change             change per minute

History is kept per run of consecutive usable records. A timestamp gap or an
unusable record ends the run, so lags and rolling windows never span it.
A feature is only produced after enough consecutive records (six, for the
30-minute rolling window).

Flow is optional. Before flow calibration is confirmed the flow value is
missing, which makes the seven flow features missing. It does not make the
record unusable for the other three sensors.

Rainfall features (8), from the hourly rainfall store (rainfall_store.py).
Each record only sees hours that had completed at its timestamp:
    rainfall_last_hour_mm               the latest completed hour
    rainfall_2h_ago_mm, rainfall_3h_ago_mm
    rainfall_total_3h / _6h / _24h / _48h   totals ending at the latest hour
    hours_since_rain                    hours since rain >= RAIN_THRESHOLD_MM,
                                        capped at 48
Rainfall features are missing when weather data is unavailable. They do not
make the record unusable either.
"""
from pathlib import Path

import numpy as np
import pandas as pd

import rainfall_store as store

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = BASE_DIR / "data" / "cleaned_sensor_data.csv"
OUTPUT_FILE = BASE_DIR / "data" / "engineered_features.csv"

INTERVAL_MINUTES = 5
INTERVAL = pd.Timedelta(minutes=INTERVAL_MINUTES)

LAG_STEPS = [1, 2, 3]
ROLLING_WINDOW = 6  # six five-minute records = 30 minutes

CORE_SENSORS = ["ph", "turbidity_ntu", "tds_ppm"]
FLOW_SENSOR = "flow_lpm"

SENSOR_FEATURE_SUFFIXES = (
    [f"lag_{lag}" for lag in LAG_STEPS]
    + ["rolling_mean_30m", "rolling_std_30m", "change_5m", "rate_of_change"]
)

RAINFALL_TOTAL_WINDOWS_HOURS = [3, 6, 24, 48]
HISTORY_CAP_HOURS = 48

# Open-Meteo reports to 0.1 mm, so anything at or above this counts as rain.
RAIN_THRESHOLD_MM = 0.1

RAINFALL_FEATURE_COLUMNS = (
    ["rainfall_last_hour_mm", "rainfall_2h_ago_mm", "rainfall_3h_ago_mm"]
    + [f"rainfall_total_{h}h" for h in RAINFALL_TOTAL_WINDOWS_HOURS]
    + ["hours_since_rain"]
)


def sensor_feature_columns(sensor):
    return [f"{sensor}_{suffix}" for suffix in SENSOR_FEATURE_SUFFIXES]


CORE_FEATURE_COLUMNS = [
    column for sensor in CORE_SENSORS for column in sensor_feature_columns(sensor)
]
FLOW_FEATURE_COLUMNS = sensor_feature_columns(FLOW_SENSOR)


def feature_columns(include_flow=True, include_rainfall=True):
    """Names of the model feature columns for the chosen feature set.

    Use include_flow=False until flow calibration is confirmed.
    """
    columns = list(CORE_FEATURE_COLUMNS)
    if include_flow:
        columns += FLOW_FEATURE_COLUMNS
    if include_rainfall:
        columns += RAINFALL_FEATURE_COLUMNS
    return columns


def _segment_ids(usable, timestamps):
    """Number the runs of consecutive usable five-minute records."""
    consecutive = timestamps.diff() == INTERVAL
    continues = usable & usable.shift(1, fill_value=False) & consecutive
    return (~continues).cumsum()


def sensor_features(df, column, usable):
    """The seven features for one sensor. Rows that are not usable stay NaN."""
    grouped = df.groupby(_segment_ids(usable, df["timestamp"]))[column]

    change = grouped.diff()

    features = {}
    for lag in LAG_STEPS:
        features[f"{column}_lag_{lag}"] = grouped.shift(lag)

    features[f"{column}_rolling_mean_30m"] = grouped.transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=ROLLING_WINDOW).mean()
    )
    features[f"{column}_rolling_std_30m"] = grouped.transform(
        lambda s: s.rolling(ROLLING_WINDOW, min_periods=ROLLING_WINDOW).std()
    )
    features[f"{column}_change_5m"] = change
    features[f"{column}_rate_of_change"] = change / INTERVAL_MINUTES

    result = pd.DataFrame(features, index=df.index)
    result.loc[~usable, :] = np.nan
    return result[sensor_feature_columns(column)]


def hourly_rainfall_features(weather):
    """Rainfall features on an unbroken hourly grid.

    The row stamped T holds rain for the hour ending at T, so it is complete
    at T. Any window containing a missing hour is NaN.
    """
    hourly = store.complete_hourly(weather)[["timestamp", store.RAIN_COLUMN]].copy()
    rain = hourly[store.RAIN_COLUMN]

    hourly["rainfall_last_hour_mm"] = rain
    hourly["rainfall_2h_ago_mm"] = rain.shift(1)
    hourly["rainfall_3h_ago_mm"] = rain.shift(2)

    for hours in RAINFALL_TOTAL_WINDOWS_HOURS:
        hourly[f"rainfall_total_{hours}h"] = rain.rolling(
            hours, min_periods=hours
        ).sum()

    # Hours since rain is only trusted when the whole capped history is known,
    # otherwise a missing hour could be hiding rain.
    last_rain = hourly["timestamp"].where(rain >= RAIN_THRESHOLD_MM).ffill()
    since = (hourly["timestamp"] - last_rain) / pd.Timedelta(hours=1)
    history_known = (
        rain.notna().rolling(HISTORY_CAP_HOURS, min_periods=HISTORY_CAP_HOURS).sum()
        == HISTORY_CAP_HOURS
    )
    hourly["hours_since_rain"] = (
        since.fillna(HISTORY_CAP_HOURS).clip(upper=HISTORY_CAP_HOURS).where(history_known)
    )

    hourly["available_at"] = hourly["timestamp"]
    return hourly[["available_at"] + RAINFALL_FEATURE_COLUMNS]


def rainfall_features(timestamps, weather):
    """Rainfall features for each sensor timestamp, or all NaN without weather."""
    if weather is None or weather.empty:
        return pd.DataFrame(
            np.nan, index=timestamps.index, columns=RAINFALL_FEATURE_COLUMNS
        )

    hourly = hourly_rainfall_features(weather).sort_values("available_at")

    # merge_asof needs both keys to have the same datetime type.
    hourly["available_at"] = hourly["available_at"].astype(timestamps.dtype)

    # Only the latest completed hour is acceptable. If it is missing the
    # record gets no rainfall features instead of older rain.
    matched = pd.merge_asof(
        timestamps.to_frame("timestamp"),
        hourly,
        left_on="timestamp",
        right_on="available_at",
        direction="backward",
        tolerance=pd.Timedelta(hours=1),
    )

    result = matched[RAINFALL_FEATURE_COLUMNS]
    result.index = timestamps.index
    return result


def build_features(df, weather=None):
    """Add all feature columns and completeness flags to a sensor dataset.

    df needs a UTC `timestamp` column, the four sensor columns and optionally
    `record_valid` and `flow_available`. weather is the rainfall store, if any.
    """
    df = df.sort_values("timestamp").reset_index(drop=True)

    if df["timestamp"].isna().any():
        raise ValueError("Invalid timestamps detected. Correct them first.")

    if df["timestamp"].duplicated().any():
        raise ValueError("Duplicate timestamps detected. Resolve them first.")

    if "record_valid" in df.columns:
        record_valid = df["record_valid"].fillna(False).astype(bool)
    else:
        record_valid = pd.Series(True, index=df.index)

    if "flow_available" in df.columns:
        flow_available = df["flow_available"].fillna(False).astype(bool)
    else:
        flow_available = df[FLOW_SENSOR].notna()

    blocks = []

    for sensor in CORE_SENSORS:
        usable = record_valid & df[sensor].notna()
        blocks.append(sensor_features(df, sensor, usable))

    flow_usable = record_valid & flow_available & df[FLOW_SENSOR].notna()
    blocks.append(sensor_features(df, FLOW_SENSOR, flow_usable))

    blocks.append(rainfall_features(df["timestamp"], weather))

    df = pd.concat([df] + blocks, axis=1)

    df["sensor_features_complete"] = df[CORE_FEATURE_COLUMNS].notna().all(axis=1)
    df["flow_features_complete"] = df[FLOW_FEATURE_COLUMNS].notna().all(axis=1)
    df["weather_available"] = df["rainfall_last_hour_mm"].notna()
    df["rainfall_features_complete"] = df[RAINFALL_FEATURE_COLUMNS].notna().all(axis=1)

    return df


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Cleaned dataset not found: {INPUT_FILE}")

    df = pd.read_csv(INPUT_FILE)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    df = df[df["timestamp"].notna()]

    for column in CORE_SENSORS + [FLOW_SENSOR]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    try:
        weather = store.load_store()
    except FileNotFoundError:
        weather = None
        print(
            "WARNING: rainfall store not found. Run rainfall_api.py first. "
            "Rainfall features will be empty."
        )

    result = build_features(df, weather)

    # Keep only records whose three core sensors have a full feature history.
    # Flow and rainfall features may still be empty; the flags say which.
    output = result[result["sensor_features_complete"]].copy()
    output.to_csv(OUTPUT_FILE, index=False)

    print("Feature engineering completed.")
    print(f"Input records: {len(result)}")
    print(f"Records with complete sensor features: {len(output)}")
    print(f"  with flow features:     {int(output['flow_features_complete'].sum())}")
    print(f"  with rainfall features: {int(output['rainfall_features_complete'].sum())}")
    print(f"Output file: {OUTPUT_FILE}")

    print(
        f"\nFeature counts: {len(CORE_FEATURE_COLUMNS)} core sensor, "
        f"{len(FLOW_FEATURE_COLUMNS)} flow, "
        f"{len(RAINFALL_FEATURE_COLUMNS)} rainfall"
    )
    print("\nFeature columns:")
    for column in feature_columns():
        print(f"- {column}")

    print(
        "\nIMPORTANT: Rainfall is hourly model data for approximate "
        "coordinates, not a rain gauge reading. If the sensor data is "
        "synthetic, these features only test the code."
    )


if __name__ == "__main__":
    main()
