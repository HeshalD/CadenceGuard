"""
Preprocessing: per-channel scaling and sliding-window construction.

Two window shapes are produced from the same underlying windows:
  - flattened (n_windows, window_size * n_features)   -> classical ML models
    (Isolation Forest, Random Forest) that expect a flat feature vector
  - sequence  (n_windows, window_size, n_features)      -> PyTorch sequence
    models (CNN-LSTM, LSTM, GRU, Transformer) that expect a time axis
Both come from the same scaler and the same window boundaries, so every
model in the comparison sees exactly the same information, just shaped
differently - which is what makes the comparison fair.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

from . import config


def fit_scaler(train_df: pd.DataFrame, feature_cols: list[str]) -> StandardScaler:
    scaler = StandardScaler()
    scaler.fit(train_df[feature_cols].astype(float).values)
    return scaler


def scale(df: pd.DataFrame, feature_cols: list[str], scaler: StandardScaler) -> np.ndarray:
    return scaler.transform(df[feature_cols].astype(float).values)


def build_windows(
    df: pd.DataFrame,
    feature_cols: list[str],
    scaler: StandardScaler,
    window_size: int = config.WINDOW_SIZE_HOURS,
):
    """
    Build sliding windows PER PUMP (never across pump boundaries). Returns:
      X_seq       - (n_windows, window_size, n_features) float32, for PyTorch models
      X_flat      - (n_windows, window_size * n_features), for classical ML models
      X_last_step - (n_windows, n_features), the scaled feature vector at the
                    window's LAST timestep (used alongside a health score for
                    Stage 2 / Stage 3 classical models)
      meta_df     - one row per window: pump_id, timestamp, and the label
                    columns for the window's last timestep
    """
    X_seq_list, X_last_list, meta_rows = [], [], []

    for pump_id, g in df.groupby("pump_id", sort=False):
        g = g.sort_values("timestamp").reset_index(drop=True)
        scaled = scale(g, feature_cols, scaler)
        n = len(g)
        if n < window_size:
            continue
        for end in range(window_size - 1, n):
            start = end - window_size + 1
            window = scaled[start:end + 1]
            X_seq_list.append(window)
            X_last_list.append(scaled[end])
            row = g.iloc[end]
            meta_rows.append({
                "pump_id": pump_id,
                "timestamp": row["timestamp"],
                "RUL_days": row.get("RUL_days", np.nan),
                "failure_mode_label": row.get("failure_mode_label", np.nan),
                "anomaly_label": row.get("anomaly_label", np.nan),
                "data_split": row.get("data_split", np.nan),
            })

    n_feat = len(feature_cols)
    if X_seq_list:
        X_seq = np.array(X_seq_list, dtype=np.float32)
    else:
        X_seq = np.empty((0, window_size, n_feat), dtype=np.float32)
    X_last_step = np.array(X_last_list, dtype=np.float32) if X_last_list else np.empty((0, n_feat), dtype=np.float32)
    X_flat = X_seq.reshape(X_seq.shape[0], -1)
    meta_df = pd.DataFrame(meta_rows)
    return X_seq, X_flat, X_last_step, meta_df
