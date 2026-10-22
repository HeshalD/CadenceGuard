
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = BASE_DIR / "data" / "sensor_weather_aligned.csv"
OUTPUT_FILE = BASE_DIR / "data" / "forecast_results.csv"
MODEL_FILE = BASE_DIR / "data" / "turbidity_forecast_model.joblib"

# Synthetic sensor data is sampled every five minutes.
FORECAST_HORIZON_INTERVALS = 3  # 15 minutes
TRAIN_FRACTION = 0.70

SENSOR_COLUMNS = [
    "ph",
    "turbidity_ntu",
    "tds_ppm",
    "flow_lpm",
]


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    required = [
        "timestamp",
        "ph",
        "turbidity_ntu",
        "tds_ppm",
        "flow_lpm",
        "previous_completed_hour_rain_mm",
    ]

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    # Build lagged sensor features using current and past readings.
    feature_columns = []

    for column in SENSOR_COLUMNS:
        for lag in [0, 1, 2, 3]:
            feature = f"{column}_lag_{lag}"
            df[feature] = df[column].shift(lag)
            feature_columns.append(feature)

    # Rolling means use current and past observations only.
    for column in SENSOR_COLUMNS:
        feature = f"{column}_rolling_mean_30m"
        df[feature] = (
            df[column].rolling(6, min_periods=6).mean()
        )
        feature_columns.append(feature)

    # Rainfall history: previous completed hour plus older
    # completed hourly values from the aligned timeline.
    rain = df["previous_completed_hour_rain_mm"]

    df["rainfall_previous_hour"] = rain
    df["rainfall_previous_3h"] = (
        rain.groupby(rain.isna().cumsum()).transform(
            lambda s: s.rolling(3, min_periods=3).sum()
        )
    )

    feature_columns.extend([
        "rainfall_previous_hour",
        "rainfall_previous_3h",
    ])

    # Target is the observed turbidity 15 minutes in the future.
    target_column = "turbidity_future_15m"
    df[target_column] = df["turbidity_ntu"].shift(
        -FORECAST_HORIZON_INTERVALS
    )

    # Missing weather at the beginning must not be replaced by
    # invented zero rainfall. Remove rows lacking required inputs.
    model_data = df.dropna(
        subset=feature_columns + [target_column]
    ).copy()

    if len(model_data) < 100:
        raise ValueError("Insufficient complete records for this test.")

    X = model_data[feature_columns]
    y = model_data[target_column]

    # Chronological split: earlier observations train the model;
    # later observations test it.
    split = int(len(model_data) * TRAIN_FRACTION)

    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]

    model = RandomForestRegressor(
        n_estimators=200,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=-1,
    )

    model.fit(X_train, y_train)
    predictions = model.predict(X_test)

    results = model_data.iloc[split:].copy()
    results["predicted_turbidity_15m"] = predictions
    results["actual_turbidity_15m"] = y_test.to_numpy()
    results["forecast_error"] = (
        results["actual_turbidity_15m"]
        - results["predicted_turbidity_15m"]
    )

    results.to_csv(OUTPUT_FILE, index=False)
    joblib.dump(
        {
            "model": model,
            "feature_columns": feature_columns,
            "forecast_horizon_minutes": 15,
        },
        MODEL_FILE,
    )

    mae = mean_absolute_error(y_test, predictions)
    rmse = np.sqrt(mean_squared_error(y_test, predictions))
    r2 = r2_score(y_test, predictions)

    print("Turbidity forecasting test completed.")
    print(f"Training records: {len(X_train)}")
    print(f"Test records: {len(X_test)}")
    print("Forecast horizon: 15 minutes")
    print(f"MAE: {mae:.4f} NTU")
    print(f"RMSE: {rmse:.4f} NTU")
    print(f"R-squared: {r2:.4f}")
    print(f"Results: {OUTPUT_FILE}")
    print(f"Model: {MODEL_FILE}")

    print("\nFirst ten predictions:")
    print(
        results[
            [
                "timestamp",
                "actual_turbidity_15m",
                "predicted_turbidity_15m",
                "forecast_error",
            ]
        ].head(10).to_string(index=False)
    )

    print(
        "\nIMPORTANT: These metrics evaluate a synthetic-data experiment, "
        "not real pump-site forecasting performance."
    )


if __name__ == "__main__":
    main()
