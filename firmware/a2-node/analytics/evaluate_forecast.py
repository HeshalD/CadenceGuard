
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "forecast_results.csv"


def calculate_metrics(actual, predicted):
    return {
        "MAE_NTU": mean_absolute_error(actual, predicted),
        "RMSE_NTU": np.sqrt(
            mean_squared_error(actual, predicted)
        ),
        "R2": r2_score(actual, predicted),
    }


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])

    required = [
        "timestamp",
        "turbidity_ntu",
        "actual_turbidity_15m",
        "predicted_turbidity_15m",
    ]

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    df = df.dropna(subset=required).copy()

    # Persistence baseline: predict that turbidity 15 minutes
    # ahead will equal the latest turbidity measurement.
    df["persistence_prediction"] = df["turbidity_ntu"]

    actual = df["actual_turbidity_15m"]

    model_metrics = calculate_metrics(
        actual,
        df["predicted_turbidity_15m"],
    )

    baseline_metrics = calculate_metrics(
        actual,
        df["persistence_prediction"],
    )

    comparison = pd.DataFrame(
        [
            {
                "model": "Random Forest",
                **model_metrics,
            },
            {
                "model": "Persistence baseline",
                **baseline_metrics,
            },
        ]
    )

    print("FORECAST EVALUATION")
    print("===================")
    print(f"Test records: {len(df)}")
    print("Forecast horizon: 15 minutes")
    print("\nMetric comparison (lower MAE/RMSE is better):")
    print(comparison.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    mae_improvement = (
        (baseline_metrics["MAE_NTU"] - model_metrics["MAE_NTU"])
        / baseline_metrics["MAE_NTU"]
        * 100
        if baseline_metrics["MAE_NTU"] > 0
        else float("nan")
    )

    print(
        f"\nRandom Forest MAE improvement over baseline: "
        f"{mae_improvement:.2f}%"
    )

    if model_metrics["MAE_NTU"] < baseline_metrics["MAE_NTU"]:
        print("Result: Random Forest has lower MAE on this test set.")
    elif model_metrics["MAE_NTU"] > baseline_metrics["MAE_NTU"]:
        print("Result: Persistence baseline has lower MAE on this test set.")
    else:
        print("Result: Both methods have equal MAE on this test set.")

    print(
        "\nReminder: this comparison uses synthetic sensor data. "
        "It does not establish real-world forecasting performance."
    )


if __name__ == "__main__":
    main()
