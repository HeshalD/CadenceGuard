"""Lightweight winning-model scoring helpers for frontend data export."""

from __future__ import annotations

import joblib
import numpy as np
import torch

from . import config, data_loader, preprocessing
from .models.classical import isolation_forest_anomaly_score
from .models.torch_nets import (
    CNNLSTMAutoencoder,
    CNNLSTMClassifier,
    CNNLSTMRegressor,
    GRURegressor,
    LSTMAutoencoder,
    TransformerRegressor,
)
from .models.torch_train import RUL_SCALE
from .stage3 import IDX_TO_CLASS


def load_stage1_scorer(winner, feature_cols, models_dir=None):
    models_dir = models_dir or config.MODELS_DIR
    if winner == "isolation_forest":
        model = joblib.load(models_dir / "stage1_artifacts.joblib")[
            "isolation_forest"
        ]
        return lambda X_seq, X_flat: isolation_forest_anomaly_score(model, X_flat)
    cls = CNNLSTMAutoencoder if winner == "cnn_lstm_ae" else LSTMAutoencoder
    model = cls(n_features=len(feature_cols))
    model.load_state_dict(torch.load(models_dir / f"stage1_{winner}.pt"))
    model.eval()

    def score(X_seq, X_flat):
        with torch.no_grad():
            x = torch.from_numpy(X_seq)
            return torch.mean((model(x) - x) ** 2, dim=(1, 2)).numpy()

    return score


def load_stage2_predictor(winner, feature_cols, models_dir=None):
    models_dir = models_dir or config.MODELS_DIR
    cls_map = {
        "cnn_lstm_reg": CNNLSTMRegressor,
        "gru_reg": GRURegressor,
        "transformer_reg": TransformerRegressor,
    }
    model = cls_map[winner](n_features=len(feature_cols))
    model.load_state_dict(torch.load(models_dir / f"stage2_{winner}.pt"))
    model.eval()

    def predict(X_seq):
        with torch.no_grad():
            return np.clip(model(torch.from_numpy(X_seq)).numpy() * RUL_SCALE, 0, None)

    return predict


def load_stage3_predictor(winner, feature_cols, models_dir=None):
    models_dir = models_dir or config.MODELS_DIR
    if winner == "random_forest":
        model = joblib.load(models_dir / "stage3_random_forest.joblib")["model"]
        return lambda X_seq, X_flat: model.predict(X_flat)
    model = CNNLSTMClassifier(
        n_features=len(feature_cols),
        n_classes=len(config.FAILURE_MODE_CLASSES),
        multitask=(winner == "shared_multitask"),
    )
    model.load_state_dict(torch.load(models_dir / f"stage3_{winner}.pt"))
    model.eval()

    def predict(X_seq, X_flat):
        with torch.no_grad():
            logits, _ = model(torch.from_numpy(X_seq))
            idx = torch.argmax(logits, dim=1).numpy()
        return np.array([IDX_TO_CLASS[i] for i in idx])

    return predict


def score_pump_with_winners(pump_id: str, winners: dict, variant: str = config.ACTIVE_VARIANT) -> object:
    variant_dirs = config.get_variant_dirs(variant)
    models_dir = variant_dirs["models"]
    feature_cols = config.FEATURE_COLS[variant]
    df = data_loader.load_variant(variant)
    splits = data_loader.split_by_time(df)
    scaler = preprocessing.fit_scaler(splits["train"], feature_cols)
    pump_df = df[df.pump_id == pump_id]
    X_seq, X_flat, _, meta = preprocessing.build_windows(pump_df, feature_cols, scaler)
    if len(meta) == 0:
        return meta

    out = meta.copy()
    out["anomaly_score"] = load_stage1_scorer(winners["stage1"], feature_cols, models_dir=models_dir)(
        X_seq, X_flat
    )
    out["RUL_days_predicted"] = load_stage2_predictor(winners["stage2"], feature_cols, models_dir=models_dir)(
        X_seq
    )
    out["failure_mode_predicted"] = load_stage3_predictor(
        winners["stage3"], feature_cols, models_dir=models_dir
    )(X_seq, X_flat)
    return out

