
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
)

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "engineered_features.csv"
OUTPUT_FILE = BASE_DIR / "data" / "anomaly_results.csv"
MODEL_FILE = BASE_DIR / "data" / "isolation_forest_model.joblib"

# Demonstration setting only.
# We use an early, synthetic baseline before the injected events.
TRAIN_FRACTION = 0.18
CONTAMINATION = 0.02
RANDOM_STATE = 42


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Feature dataset not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])
    df = df.sort_values("timestamp").reset_index(drop=True)

    # Select only numeric features created by feature engineering.
    # Do NOT use timestamps, data_source, or injected_anomaly
    # as model inputs.
    feature_columns = [
        column
        for column in df.columns
        if (
            "_lag_" in column
            or "_rolling_mean_" in column
            or "_rolling_std_" in column
            or "_change_" in column
            or column == "rainfall_total_previous_30m"
        )
    ]

    if not feature_columns:
        raise ValueError("No feature columns found.")

    X = df[feature_columns].replace([np.inf, -np.inf], np.nan)

    # Do not silently impute missing engineered features.
    valid_rows = X.notna().all(axis=1)
    df = df.loc[valid_rows].reset_index(drop=True)
    X = X.loc[valid_rows].reset_index(drop=True)

    if len(df) < 100:
        raise ValueError(
            "Not enough complete records for this demonstration."
        )

    # Chronological split: never randomly mix future observations
    # into the baseline training period.
    split_index = int(len(df) * TRAIN_FRACTION)

    X_train = X.iloc[:split_index]
    X_test = X.iloc[split_index:]

    if len(X_train) == 0 or len(X_test) == 0:
        raise ValueError("Training or evaluation split is empty.")

    # In this synthetic experiment, the initial baseline period
    # is designed to precede all injected anomaly events.
    if "injected_anomaly" in df.columns:
        baseline_labels = (
            df["injected_anomaly"]
            .iloc[:split_index]
            .astype(bool)
        )

        if baseline_labels.any():
            raise ValueError(
                "The synthetic training period contains injected "
                "events. Choose a clean baseline period for this test."
            )

    print("Training Isolation Forest...")
    print(f"Features: {len(feature_columns)}")
    print(f"Baseline training records: {len(X_train)}")
    print(f"Held-out evaluation records: {len(X_test)}")

    # Unsupervised model: no anomaly labels are passed to fit().
    model = IsolationForest(
        n_estimators=200,
        contamination=CONTAMINATION,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )

    model.fit(X_train)

    # Isolation Forest returns:
    #  1  = inlier
    # -1  = outlier
    predictions = model.predict(X_test)

    # Lower decision_function values are more anomalous.
    decision_scores = model.decision_function(X_test)

    results = df.iloc[split_index:].copy()
    results["anomaly_score"] = -decision_scores
    results["isolation_forest_prediction"] = predictions
    results["is_anomaly"] = predictions == -1

    results.to_csv(OUTPUT_FILE, index=False)
    joblib.dump(model, MODEL_FILE)

    print("\nDetection summary:")
    print(f"Predicted anomalies: {results['is_anomaly'].sum()}")
    print(f"Evaluation records: {len(results)}")
    print(f"Results saved to: {OUTPUT_FILE}")
    print(f"Model saved to: {MODEL_FILE}")

    # Synthetic labels are used ONLY for post-training evaluation.
    # They are never supplied to model.fit().
    if "injected_anomaly" in results.columns:
        y_true = results["injected_anomaly"].astype(bool)
        y_pred = results["is_anomaly"]

        print("\nSynthetic test-label evaluation:")
        print("These metrics apply only to the artificial dataset.")

        print(
            classification_report(
                y_true,
                y_pred,
                labels=[False, True],
                target_names=["Synthetic normal", "Injected anomaly"],
                zero_division=0,
            )
        )

        print("Confusion matrix [normal, anomaly]:")
        print(
            confusion_matrix(
                y_true,
                y_pred,
                labels=[False, True],
            )
        )

        print(
            "Precision:",
            round(precision_score(y_true, y_pred, zero_division=0), 3),
        )
        print(
            "Recall:",
            round(recall_score(y_true, y_pred, zero_division=0), 3),
        )
        print(
            "F1 score:",
            round(f1_score(y_true, y_pred, zero_division=0), 3),
        )

    print("\nFirst ten scored records:")
    print(
        results[
            [
                "timestamp",
                "anomaly_score",
                "isolation_forest_prediction",
                "is_anomaly",
            ]
        ].head(10).to_string(index=False)
    )


if __name__ == "__main__":
    main()
