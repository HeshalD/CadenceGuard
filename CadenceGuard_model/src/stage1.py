"""
Stage 1 - Anomaly Detection: trains and evaluates all three candidate models
on the SAME data, and picks a winner.

Methodology (same for every candidate, so the comparison is fair):
  - Trained ONLY on healthy ("Normal") windows from the train split - the
    whole point of this stage is that it never needs failure examples.
  - Early-stopped against reconstruction/behaviour on healthy VAL windows.
  - Evaluated on the FULL test split (healthy + failing windows) against the
    ground-truth anomaly_label, using a per-model threshold calibrated as the
    90th percentile of that model's own anomaly score on healthy TRAIN data
    (consistent with the "Watch" alert-level boundary used elsewhere).
  - Ranked by ROC-AUC (threshold-independent) as the primary accuracy metric,
    with precision/recall/F1 reported alongside for interpretability, and
    training time / parameter count / inference latency reported as the
    efficiency side of "most accurate and efficient".
"""

from __future__ import annotations

import time

import joblib
import numpy as np
import torch

from . import config, data_loader, preprocessing, evaluate
from .selection import pick_winner
from .models.torch_nets import CNNLSTMAutoencoder, LSTMAutoencoder
from .models.torch_train import train_autoencoder, measure_inference_latency
from .models.classical import fit_isolation_forest, isolation_forest_anomaly_score


def _torch_recon_error(model, X: np.ndarray) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        recon = model(torch.from_numpy(X))
        err = torch.mean((recon - torch.from_numpy(X)) ** 2, dim=(1, 2))
    return err.numpy()


def run_stage1_comparison(variant: str = config.ACTIVE_VARIANT, verbose: bool = True) -> dict:
    torch.manual_seed(config.RANDOM_STATE)
    np.random.seed(config.RANDOM_STATE)
    if verbose:
        print(f"\n{'=' * 70}\nSTAGE 1 - Anomaly Detection ({variant}): comparing {config.STAGE1_MODELS}\n{'=' * 70}")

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

    healthy_train = (windows["train"]["meta"]["failure_mode_label"] == "Normal").values
    healthy_val = (windows["val"]["meta"]["failure_mode_label"] == "Normal").values

    X_train_seq_h = windows["train"]["X_seq"][healthy_train]
    X_val_seq_h = windows["val"]["X_seq"][healthy_val]
    X_train_flat_h = windows["train"]["X_flat"][healthy_train]

    X_test_seq = windows["test"]["X_seq"]
    X_test_flat = windows["test"]["X_flat"]
    y_test_binary = windows["test"]["meta"]["anomaly_label"].fillna(0).astype(int).values

    results = {}
    artifacts = {}

    # ---------------- CNN-LSTM Autoencoder (current pick) ----------------
    if verbose:
        print("\n  Training CNN-LSTM Autoencoder (current pick)...")
    model = CNNLSTMAutoencoder(n_features=len(feature_cols))
    out = train_autoencoder(model, X_train_seq_h, X_val_seq_h, verbose=verbose)
    train_score = _torch_recon_error(out["model"], X_train_seq_h)
    threshold = float(np.percentile(train_score, 90))
    test_score = _torch_recon_error(out["model"], X_test_seq)
    latency = measure_inference_latency(lambda X: _torch_recon_error(out["model"], X), X_test_seq) / len(X_test_seq)
    m = evaluate.anomaly_metrics(y_test_binary, test_score, threshold)
    results["cnn_lstm_ae"] = {**m, "training_time_seconds": out["training_time_seconds"],
                               "n_parameters": out["n_parameters"], "epochs_run": out["epochs_run"],
                               "inference_latency_ms_per_window": latency, "threshold": threshold}
    artifacts["cnn_lstm_ae"] = {"model": out["model"], "test_score": test_score, "history": out["history"]}

    # ---------------- Plain LSTM Autoencoder (alternative 1) ----------------
    if verbose:
        print("\n  Training Plain LSTM Autoencoder (alternative 1)...")
    model2 = LSTMAutoencoder(n_features=len(feature_cols))
    out2 = train_autoencoder(model2, X_train_seq_h, X_val_seq_h, verbose=verbose)
    train_score2 = _torch_recon_error(out2["model"], X_train_seq_h)
    threshold2 = float(np.percentile(train_score2, 90))
    test_score2 = _torch_recon_error(out2["model"], X_test_seq)
    latency2 = measure_inference_latency(lambda X: _torch_recon_error(out2["model"], X), X_test_seq) / len(X_test_seq)
    m2 = evaluate.anomaly_metrics(y_test_binary, test_score2, threshold2)
    results["lstm_ae"] = {**m2, "training_time_seconds": out2["training_time_seconds"],
                           "n_parameters": out2["n_parameters"], "epochs_run": out2["epochs_run"],
                           "inference_latency_ms_per_window": latency2, "threshold": threshold2}
    artifacts["lstm_ae"] = {"model": out2["model"], "test_score": test_score2, "history": out2["history"]}

    # ---------------- Isolation Forest (alternative 2) ----------------
    if verbose:
        print("\n  Training Isolation Forest (alternative 2)...")
    out3 = fit_isolation_forest(X_train_flat_h)
    train_score3 = isolation_forest_anomaly_score(out3["model"], X_train_flat_h)
    threshold3 = float(np.percentile(train_score3, 90))
    t0 = time.time()
    test_score3 = isolation_forest_anomaly_score(out3["model"], X_test_flat)
    latency3 = (time.time() - t0) * 1000.0 / len(X_test_flat)
    m3 = evaluate.anomaly_metrics(y_test_binary, test_score3, threshold3)
    results["isolation_forest"] = {**m3, "training_time_seconds": out3["training_time_seconds"],
                                    "n_parameters": out3["n_parameters"], "epochs_run": None,
                                    "inference_latency_ms_per_window": latency3, "threshold": threshold3}
    artifacts["isolation_forest"] = {"model": out3["model"], "test_score": test_score3, "history": None}

    # ---------------- Pick winner: highest ROC-AUC, efficiency breaks ties ----------------
    selection = pick_winner(results, primary_key="roc_auc", higher_is_better=True, tolerance=0.01)
    winner = selection["winner"]
    if verbose:
        decided = "accuracy" if selection["decided_by"] == "accuracy" else \
            f"TIED on accuracy with {selection['tied_candidates']} -> efficiency"
        print(f"\n  Stage 1 winner: {config.STAGE_MODEL_LABELS[winner]}  (decided by {decided})")
        for name, r in results.items():
            tag = "  <-- WINNER" if name == winner else ""
            print(f"    {config.STAGE_MODEL_LABELS[name]:45s} AUC={r['roc_auc']:.3f} "
                  f"F1={r['f1']:.3f} train={r['training_time_seconds']:.1f}s{tag}")

    # ---------------- Save artifacts ----------------
    variant_dirs = config.get_variant_dirs(variant)
    models_dir = variant_dirs["models"]
    payload_joblib = {
        "scaler": scaler, "feature_cols": feature_cols, "window_size": config.WINDOW_SIZE_HOURS,
        "isolation_forest": artifacts["isolation_forest"]["model"],
        "thresholds": {k: results[k]["threshold"] for k in results},
        "winner": winner,
    }
    joblib.dump(payload_joblib, models_dir / "stage1_artifacts.joblib")
    torch.save(artifacts["cnn_lstm_ae"]["model"].state_dict(), models_dir / "stage1_cnn_lstm_ae.pt")
    torch.save(artifacts["lstm_ae"]["model"].state_dict(), models_dir / "stage1_lstm_ae.pt")

    if variant == config.ACTIVE_VARIANT:
        joblib.dump(payload_joblib, config.MODELS_DIR / "stage1_artifacts.joblib")
        torch.save(artifacts["cnn_lstm_ae"]["model"].state_dict(), config.MODELS_DIR / "stage1_cnn_lstm_ae.pt")
        torch.save(artifacts["lstm_ae"]["model"].state_dict(), config.MODELS_DIR / "stage1_lstm_ae.pt")

    return {
        "results": results, "winner": winner, "selection": selection, "artifacts": artifacts,
        "windows": windows, "y_test_binary": y_test_binary, "feature_cols": feature_cols,
        "scaler": scaler, "variant": variant,
    }
