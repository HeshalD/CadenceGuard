
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
)

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "engineered_features.csv"
OUTPUT_FILE = BASE_DIR / "data" / "anomaly_results_v2.csv"
MODEL_FILE = BASE_DIR / "data" / "isolation_forest_model_v2.joblib"

TRAIN_FRACTION = 0.15
CALIBRATION_FRACTION = 0.04

# Provisional threshold: flag scores above the 95th percentile
# of the separate baseline calibration period.
BASELINE_SCORE_PERCENTILE = 95

FEATURE_MARKERS = (
    "_lag_",
    "_rolling_mean_",
    "_rolling_std_",
    "_change_",
)


def main():
    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    feature_columns = [
        c for c in df.columns
        if any(marker in c for marker in FEATURE_MARKERS)
        or c == "rainfall_total_previous_30m"
    ]

    X = df[feature_columns].replace([np.inf, -np.inf], np.nan)

    complete = X.notna().all(axis=1)
    df = df.loc[complete].reset_index(drop=True)
    X = X.loc[complete].reset_index(drop=True)

    n = len(df)
    train_end = int(n * TRAIN_FRACTION)
    calibration_end = int(
        n * (TRAIN_FRACTION + CALIBRATION_FRACTION)
    )

    X_train = X.iloc[:train_end]
    X_calibration = X.iloc[train_end:calibration_end]
    X_test = X.iloc[calibration_end:]

    if min(len(X_train), len(X_calibration), len(X_test)) == 0:
        raise ValueError("A data split is empty.")

    # Verify the synthetic calibration period is free of injected events.
    # This check is for this controlled experiment only.
    if "injected_anomaly" in df.columns:
        calibration_labels = (
            df["injected_anomaly"]
            .iloc[train_end:calibration_end]
            .astype(bool)
        )
        if calibration_labels.any():
            raise ValueError(
                "Calibration period contains injected events. "
                "Choose a clean baseline calibration window."
            )

    model = IsolationForest(
        n_estimators=200,
        contamination="auto",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train)

    # Larger scores mean more anomalous.
    calibration_scores = -model.decision_function(X_calibration)

    threshold = float(
        np.percentile(
            calibration_scores,
            BASELINE_SCORE_PERCENTILE,
        )
    )

    test_scores = -model.decision_function(X_test)
    test_predictions = test_scores >= threshold

    results = df.iloc[calibration_end:].copy()
    results["anomaly_score"] = test_scores
    results["threshold"] = threshold
    results["is_anomaly"] = test_predictions

    results.to_csv(OUTPUT_FILE, index=False)

    # Persist both the model and its separately calibrated threshold.
    joblib.dump(
        {
            "model": model,
            "threshold": threshold,
            "feature_columns": feature_columns,
            "threshold_percentile": BASELINE_SCORE_PERCENTILE,
        },
        MODEL_FILE,
    )

    print("ISOLATION FOREST V2")
    print("===================")
    print(f"Training records: {len(X_train)}")
    print(f"Calibration records: {len(X_calibration)}")
    print(f"Evaluation records: {len(X_test)}")
    print(f"Features: {len(feature_columns)}")
    print(f"Threshold percentile: {BASELINE_SCORE_PERCENTILE}")
    print(f"Calibrated threshold: {threshold:.6f}")
    print(f"Predicted anomalies: {int(test_predictions.sum())}")
    print(f"Results: {OUTPUT_FILE}")
    print(f"Model: {MODEL_FILE}")

    if "injected_anomaly" in results.columns:
        y_true = results["injected_anomaly"].astype(bool)

        tn, fp, fn, tp = confusion_matrix(
            y_true, test_predictions, labels=[False, True]
        ).ravel()

        print("\nSynthetic evaluation only")
        print(f"True negatives : {tn}")
        print(f"False positives: {fp}")
        print(f"False negatives: {fn}")
        print(f"True positives : {tp}")
        print(
            "Precision:",
            round(precision_score(y_true, test_predictions, zero_division=0), 3),
        )
        print(
            "Recall:",
            round(recall_score(y_true, test_predictions, zero_division=0), 3),
        )
        print(
            "F1 score:",
            round(f1_score(y_true, test_predictions, zero_division=0), 3),
        )

    print(
        "\nReminder: this threshold is provisional. "
        "It must be validated on representative field data."
    )


if __name__ == "__main__":
    main()
