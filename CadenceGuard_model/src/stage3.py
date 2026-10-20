"""
Stage 3 - Failure-Mode Classification: trains and evaluates all three
candidate classifiers on the same data, and picks a winner.

Methodology: all three see the full train split (all classes). The two
neural candidates share IDENTICAL backbone capacity (same CNN-LSTM encoder
size) - the only difference is whether the RUL head is attached and trained
jointly (shared_multitask) or not (separate_classifier) - isolating exactly
one variable per the literature-review reasoning. Ranked by macro-F1 (robust
to the class imbalance between Normal/Mechanical/Chemical) as the primary
accuracy metric.
"""

from __future__ import annotations

import time

import numpy as np
import torch

from . import config, data_loader, preprocessing, evaluate
from .selection import pick_winner
from .models.torch_nets import CNNLSTMClassifier
from .models.torch_train import train_classifier, measure_inference_latency
from .models.classical import fit_random_forest_classifier


CLASS_TO_IDX = {c: i for i, c in enumerate(config.FAILURE_MODE_CLASSES)}
IDX_TO_CLASS = {i: c for c, i in CLASS_TO_IDX.items()}


def _torch_predict_class(model, X: np.ndarray) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        logits, _ = model(torch.from_numpy(X))
        pred_idx = torch.argmax(logits, dim=1).numpy()
    return pred_idx


def run_stage3_comparison(variant: str = config.ACTIVE_VARIANT, verbose: bool = True) -> dict:
    torch.manual_seed(config.RANDOM_STATE)
    np.random.seed(config.RANDOM_STATE)
    if verbose:
        print(f"\n{'=' * 70}\nSTAGE 3 - Failure-Mode Classification ({variant}): comparing {config.STAGE3_MODELS}\n{'=' * 70}")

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

    def class_idx(meta):
        return meta["failure_mode_label"].map(CLASS_TO_IDX).values.astype(np.int64)

    X_train, y_train_idx = windows["train"]["X_seq"], class_idx(windows["train"]["meta"])
    X_val, y_val_idx = windows["val"]["X_seq"], class_idx(windows["val"]["meta"])
    X_test, y_test_idx = windows["test"]["X_seq"], class_idx(windows["test"]["meta"])
    y_train_rul = windows["train"]["meta"]["RUL_days"].values
    y_val_rul = windows["val"]["meta"]["RUL_days"].values
    y_test_labels = windows["test"]["meta"]["failure_mode_label"].values

    variant_dirs = config.get_variant_dirs(variant)
    models_dir = variant_dirs["models"]

    results, artifacts = {}, {}

    # ---------------- Shared-encoder multi-task (current pick) ----------------
    if verbose:
        print("\n  Training Shared-Encoder Multi-Task model (current pick)...")
    model1 = CNNLSTMClassifier(n_features=len(feature_cols), n_classes=len(config.FAILURE_MODE_CLASSES),
                                multitask=True)
    out1 = train_classifier(model1, X_train, y_train_idx, X_val, y_val_idx,
                             y_train_rul=y_train_rul, y_val_rul=y_val_rul, verbose=verbose)
    pred_idx1 = _torch_predict_class(out1["model"], X_test)
    pred_labels1 = np.array([IDX_TO_CLASS[i] for i in pred_idx1])
    latency1 = measure_inference_latency(lambda X: _torch_predict_class(out1["model"], X), X_test) / len(X_test)
    m1 = evaluate.classification_metrics(y_test_labels, pred_labels1, config.FAILURE_MODE_CLASSES)
    results["shared_multitask"] = {**m1, "training_time_seconds": out1["training_time_seconds"],
                                    "n_parameters": out1["n_parameters"], "epochs_run": out1["epochs_run"],
                                    "inference_latency_ms_per_window": latency1}
    artifacts["shared_multitask"] = {"model": out1["model"], "pred_labels": pred_labels1, "history": out1["history"]}
    torch.save(out1["model"].state_dict(), models_dir / "stage3_shared_multitask.pt")
    if variant == config.ACTIVE_VARIANT:
        torch.save(out1["model"].state_dict(), config.MODELS_DIR / "stage3_shared_multitask.pt")

    # ---------------- Separate single-task classifier (alternative 1) ----------------
    if verbose:
        print("\n  Training Separate Single-Task Classifier (alternative 1)...")
    model2 = CNNLSTMClassifier(n_features=len(feature_cols), n_classes=len(config.FAILURE_MODE_CLASSES),
                                multitask=False)
    out2 = train_classifier(model2, X_train, y_train_idx, X_val, y_val_idx, verbose=verbose)
    pred_idx2 = _torch_predict_class(out2["model"], X_test)
    pred_labels2 = np.array([IDX_TO_CLASS[i] for i in pred_idx2])
    latency2 = measure_inference_latency(lambda X: _torch_predict_class(out2["model"], X), X_test) / len(X_test)
    m2 = evaluate.classification_metrics(y_test_labels, pred_labels2, config.FAILURE_MODE_CLASSES)
    results["separate_classifier"] = {**m2, "training_time_seconds": out2["training_time_seconds"],
                                       "n_parameters": out2["n_parameters"], "epochs_run": out2["epochs_run"],
                                       "inference_latency_ms_per_window": latency2}
    artifacts["separate_classifier"] = {"model": out2["model"], "pred_labels": pred_labels2, "history": out2["history"]}
    torch.save(out2["model"].state_dict(), models_dir / "stage3_separate_classifier.pt")
    if variant == config.ACTIVE_VARIANT:
        torch.save(out2["model"].state_dict(), config.MODELS_DIR / "stage3_separate_classifier.pt")

    # ---------------- Random Forest Classifier (alternative 2) ----------------
    if verbose:
        print("\n  Training Random Forest Classifier (alternative 2)...")
    y_train_labels = windows["train"]["meta"]["failure_mode_label"].values
    out3 = fit_random_forest_classifier(windows["train"]["X_flat"], y_train_labels)
    t0 = time.time()
    pred_labels3 = out3["model"].predict(windows["test"]["X_flat"])
    latency3 = (time.time() - t0) * 1000.0 / len(windows["test"]["X_flat"])
    m3 = evaluate.classification_metrics(y_test_labels, pred_labels3, config.FAILURE_MODE_CLASSES)
    results["random_forest"] = {**m3, "training_time_seconds": out3["training_time_seconds"],
                                 "n_parameters": out3["n_parameters"], "epochs_run": None,
                                 "inference_latency_ms_per_window": latency3}
    artifacts["random_forest"] = {"model": out3["model"], "pred_labels": pred_labels3, "history": None}

    import joblib
    rf_payload = {"model": out3["model"], "scaler": scaler, "feature_cols": feature_cols}
    joblib.dump(rf_payload, models_dir / "stage3_random_forest.joblib")
    if variant == config.ACTIVE_VARIANT:
        joblib.dump(rf_payload, config.MODELS_DIR / "stage3_random_forest.joblib")

    # ---------------- Pick winner: highest macro-F1, efficiency breaks ties ----------------
    selection = pick_winner(results, primary_key="f1_macro", higher_is_better=True, tolerance=0.01)
    winner = selection["winner"]
    if verbose:
        decided = "accuracy" if selection["decided_by"] == "accuracy" else \
            f"TIED on accuracy with {selection['tied_candidates']} -> efficiency"
        print(f"\n  Stage 3 winner: {config.STAGE_MODEL_LABELS[winner]}  (decided by {decided})")
        for name, r in results.items():
            tag = "  <-- WINNER" if name == winner else ""
            print(f"    {config.STAGE_MODEL_LABELS[name]:45s} F1={r['f1_macro']:.3f} "
                  f"Acc={r['accuracy']:.3f} train={r['training_time_seconds']:.1f}s{tag}")

    return {
        "results": results, "winner": winner, "selection": selection, "artifacts": artifacts,
        "windows": windows, "y_test_labels": y_test_labels, "feature_cols": feature_cols, "scaler": scaler,
        "variant": variant,
    }
