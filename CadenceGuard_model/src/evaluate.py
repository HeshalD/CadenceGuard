"""
Evaluation metrics - shared by every model in every stage's comparison, so
every candidate is scored by literally the same function.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    mean_absolute_error, mean_squared_error,
    accuracy_score, f1_score, precision_score, recall_score,
    confusion_matrix, classification_report, roc_auc_score,
)


def anomaly_metrics(y_true_binary: np.ndarray, anomaly_score: np.ndarray,
                     threshold: float) -> dict:
    y_pred_binary = (anomaly_score >= threshold).astype(int)
    precision = float(precision_score(y_true_binary, y_pred_binary, zero_division=0))
    recall = float(recall_score(y_true_binary, y_pred_binary, zero_division=0))
    f1 = float(f1_score(y_true_binary, y_pred_binary, zero_division=0))
    try:
        auc = float(roc_auc_score(y_true_binary, anomaly_score))
    except ValueError:
        auc = float("nan")  # only one class present in y_true - can't compute AUC
    return {"precision": precision, "recall": recall, "f1": f1, "roc_auc": auc}


def rul_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    mae = float(mean_absolute_error(y_true, y_pred))
    return {"rmse": rmse, "mae": mae}


def classification_metrics(y_true, y_pred, labels) -> dict:
    acc = float(accuracy_score(y_true, y_pred))
    f1_macro = float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0))
    cm = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    report = classification_report(y_true, y_pred, labels=labels, zero_division=0, output_dict=True)
    return {"accuracy": acc, "f1_macro": f1_macro, "confusion_matrix": cm,
            "labels": labels, "report": report}
