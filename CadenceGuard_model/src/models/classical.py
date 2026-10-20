"""
Classical (non-deep-learning) candidates in the comparison:
  - Isolation Forest        (Stage 1 alternative)
  - Random Forest Classifier (Stage 3 alternative)
Both operate on the FLATTENED window (all timesteps concatenated into one
feature vector) since they have no built-in notion of a time axis - this is
the same flattening approach used throughout, just handed to a model that
treats every position as an independent feature.
"""

from __future__ import annotations

import time

import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier

from .. import config


def fit_isolation_forest(X_train_flat_healthy: np.ndarray) -> dict:
    t0 = time.time()
    model = IsolationForest(
        n_estimators=200, contamination="auto", random_state=config.RANDOM_STATE, n_jobs=-1,
    )
    model.fit(X_train_flat_healthy)
    training_time = time.time() - t0
    # Isolation Forest has no learned weight count in the neural-network
    # sense; report total leaf-node count across the forest as the closest
    # analogue of "model complexity" for the efficiency comparison.
    n_leaves = sum(tree.tree_.node_count for tree in model.estimators_)
    return {"model": model, "training_time_seconds": training_time, "n_parameters": int(n_leaves)}


def isolation_forest_anomaly_score(model: IsolationForest, X_flat: np.ndarray) -> np.ndarray:
    """Higher = more anomalous (sklearn's score_samples is the opposite
    convention, so it's negated here to match the autoencoders' convention
    of 'higher reconstruction error = more anomalous')."""
    return -model.score_samples(X_flat)


def fit_random_forest_classifier(X_train_flat: np.ndarray, y_train: np.ndarray) -> dict:
    t0 = time.time()
    model = RandomForestClassifier(
        n_estimators=300, max_depth=None, min_samples_leaf=1,
        random_state=config.RANDOM_STATE, n_jobs=-1,
    )
    model.fit(X_train_flat, y_train)
    training_time = time.time() - t0
    n_leaves = sum(tree.tree_.node_count for tree in model.estimators_)
    return {"model": model, "training_time_seconds": training_time, "n_parameters": int(n_leaves)}
