"""
Stage 2 - Remaining Useful Life Estimation: trains and evaluates all three
candidate regressors on the same data, and picks a winner.

Methodology: all three see the full (not healthy-only) train split, since
RUL regression needs the whole degradation trajectory to learn from. Ranked
by RMSE (days) on the held-out test split as the primary accuracy metric;
training time, parameter count, and inference latency reported as the
efficiency side of the comparison.
"""

from __future__ import annotations

import time

import numpy as np
import torch

from . import config, data_loader, preprocessing, evaluate
from .selection import pick_winner
from .models.torch_nets import CNNLSTMRegressor, GRURegressor, TransformerRegressor
from .models.torch_train import train_regressor, measure_inference_latency, RUL_SCALE


def _torch_predict_rul(model, X: np.ndarray) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        pred = model(torch.from_numpy(X)).numpy()
    return pred * RUL_SCALE


def run_stage2_comparison(variant: str = config.ACTIVE_VARIANT, verbose: bool = True) -> dict:
    torch.manual_seed(config.RANDOM_STATE)
    np.random.seed(config.RANDOM_STATE)
    if verbose:
        print(f"\n{'=' * 70}\nSTAGE 2 - RUL Estimation ({variant}): comparing {config.STAGE2_MODELS}\n{'=' * 70}")

    df = data_loader.load_variant(variant)
    splits = data_loader.split_by_time(df)
    feature_cols = config.FEATURE_COLS[variant]
    scaler = preprocessing.fit_scaler(splits["train"], feature_cols)

    windows = {}
    for split_name, split_df in splits.items():
        X_seq, X_flat, X_last, meta = preprocessing.build_windows(split_df, feature_cols, scaler)
        windows[split_name] = {"X_seq": X_seq, "X_flat": X_flat, "X_last": X_last, "meta": meta}
        if verbose:
            print(f"  {split_name}: {len(split_df)} rows -> {X_seq.shape[0]} windows")

    X_train, y_train = windows["train"]["X_seq"], windows["train"]["meta"]["RUL_days"].values
    X_val, y_val = windows["val"]["X_seq"], windows["val"]["meta"]["RUL_days"].values
    X_test, y_test = windows["test"]["X_seq"], windows["test"]["meta"]["RUL_days"].values

    candidates = {
        "cnn_lstm_reg": CNNLSTMRegressor(n_features=len(feature_cols)),
        "gru_reg": GRURegressor(n_features=len(feature_cols)),
        "transformer_reg": TransformerRegressor(n_features=len(feature_cols)),
    }

    variant_dirs = config.get_variant_dirs(variant)
    models_dir = variant_dirs["models"]

    results, artifacts = {}, {}
    for name, model in candidates.items():
        if verbose:
            print(f"\n  Training {config.STAGE_MODEL_LABELS[name]}"
                  f"{' (current pick)' if name == config.STAGE2_CURRENT_PICK else ''}...")
        out = train_regressor(model, X_train, y_train, X_val, y_val, verbose=verbose)
        y_pred = _torch_predict_rul(out["model"], X_test)
        y_pred = np.clip(y_pred, 0, None)
        latency = measure_inference_latency(lambda X: _torch_predict_rul(out["model"], X), X_test) / len(X_test)
        m = evaluate.rul_metrics(y_test, y_pred)
        results[name] = {**m, "training_time_seconds": out["training_time_seconds"],
                          "n_parameters": out["n_parameters"], "epochs_run": out["epochs_run"],
                          "inference_latency_ms_per_window": latency}
        artifacts[name] = {"model": out["model"], "y_pred": y_pred, "history": out["history"]}
        torch.save(out["model"].state_dict(), models_dir / f"stage2_{name}.pt")
        if variant == config.ACTIVE_VARIANT:
            torch.save(out["model"].state_dict(), config.MODELS_DIR / f"stage2_{name}.pt")

    # Tolerance: two RUL models are considered "tied" if within 1 day RMSE of
    # each other - a difference that small isn't meaningfully actionable for
    # maintenance scheduling.
    selection = pick_winner(results, primary_key="rmse", higher_is_better=False, tolerance=1.0)
    winner = selection["winner"]
    if verbose:
        decided = "accuracy" if selection["decided_by"] == "accuracy" else \
            f"TIED on accuracy with {selection['tied_candidates']} -> efficiency"
        print(f"\n  Stage 2 winner: {config.STAGE_MODEL_LABELS[winner]}  (decided by {decided})")
        for name, r in results.items():
            tag = "  <-- WINNER" if name == winner else ""
            print(f"    {config.STAGE_MODEL_LABELS[name]:45s} RMSE={r['rmse']:.2f}d "
                  f"MAE={r['mae']:.2f}d train={r['training_time_seconds']:.1f}s{tag}")

    return {
        "results": results, "winner": winner, "selection": selection, "artifacts": artifacts,
        "windows": windows, "y_test": y_test, "feature_cols": feature_cols, "scaler": scaler,
        "variant": variant,
    }
