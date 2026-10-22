
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
)

BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_FILE = BASE_DIR / "data" / "anomaly_results.csv"


def report_metrics(name, y_true, y_pred):
    tn, fp, fn, tp = confusion_matrix(
        y_true,
        y_pred,
        labels=[False, True],
    ).ravel()

    precision = precision_score(
        y_true, y_pred, zero_division=0
    )
    recall = recall_score(
        y_true, y_pred, zero_division=0
    )
    f1 = f1_score(
        y_true, y_pred, zero_division=0
    )

    print(f"\n{name}")
    print("-" * len(name))
    print(f"True negatives : {tn}")
    print(f"False positives: {fp}")
    print(f"False negatives: {fn}")
    print(f"True positives : {tp}")
    print(f"Precision      : {precision:.3f}")
    print(f"Recall         : {recall:.3f}")
    print(f"F1 score       : {f1:.3f}")


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE, parse_dates=["timestamp"])

    required = [
        "timestamp",
        "anomaly_score",
        "isolation_forest_prediction",
        "injected_anomaly",
    ]

    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    # CSV readers can represent Boolean values differently.
    labels = df["injected_anomaly"].astype(str).str.lower()
    df["injected_anomaly"] = labels.map({
        "true": True,
        "false": False,
        "1": True,
        "0": False,
    })

    df["anomaly_score"] = pd.to_numeric(
        df["anomaly_score"], errors="coerce"
    )

    df = df.dropna(
        subset=["injected_anomaly", "anomaly_score"]
    ).copy()

    df["injected_anomaly"] = df["injected_anomaly"].astype(bool)
    df["isolation_forest_prediction"] = pd.to_numeric(
        df["isolation_forest_prediction"]
    )

    y_true = df["injected_anomaly"]
    default_pred = df["isolation_forest_prediction"] == -1

    print("ANOMALY SCORE INVESTIGATION")
    print("===========================")
    print(f"Evaluation records: {len(df)}")
    print(f"Injected anomalies: {int(y_true.sum())}")
    print(f"Normal records: {int((~y_true).sum())}")

    print("\nScore distribution by synthetic label:")
    print(
        df.groupby("injected_anomaly")["anomaly_score"]
        .agg(["count", "mean", "median", "min", "max"])
        .to_string()
    )

    report_metrics(
        "Current Isolation Forest decisions",
        y_true,
        default_pred,
    )

    # Rank all observations from most to least anomalous.
    ranked = df.sort_values(
        "anomaly_score", ascending=False
    ).copy()

    print("\nTop 20 observations by anomaly score:")
    print(
        ranked[
            [
                "timestamp",
                "anomaly_score",
                "injected_anomaly",
                "isolation_forest_prediction",
            ]
        ].head(20).to_string(index=False)
    )

    # Show every injected event and its rank.
    ranked["score_rank"] = np.arange(1, len(ranked) + 1)
    event_rows = ranked[ranked["injected_anomaly"]]

    print("\nInjected events ranked by anomaly score:")
    print(
        event_rows[
            [
                "timestamp",
                "anomaly_score",
                "score_rank",
                "isolation_forest_prediction",
            ]
        ].sort_values("score_rank").to_string(index=False)
    )

    # Diagnostic comparisons only: these thresholds use the
    # evaluation scores, so they are NOT final model thresholds.
    for percentile in [95, 98, 99]:
        threshold = df["anomaly_score"].quantile(
            percentile / 100
        )
        prediction = df["anomaly_score"] >= threshold

        report_metrics(
            f"Diagnostic: top-score {100 - percentile}% "
            f"(threshold={threshold:.5f})",
            y_true,
            prediction,
        )

    print(
        "\nIMPORTANT: Percentile comparisons are diagnostic only. "
        "Do not select a production threshold from this test set."
    )


if __name__ == "__main__":
    main()
