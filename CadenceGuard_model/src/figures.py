"""
Generates the static comparison figures saved to outputs/figures/, used by
both the notebooks and as a fallback inside the Streamlit frontend.
"""

from __future__ import annotations

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import torch

from . import config, data_loader, preprocessing
from .models.torch_nets import (
    CNNLSTMAutoencoder, LSTMAutoencoder, CNNLSTMRegressor, GRURegressor,
    TransformerRegressor, CNNLSTMClassifier,
)
from .models.classical import isolation_forest_anomaly_score
from .models.torch_train import RUL_SCALE
from .stage3 import IDX_TO_CLASS

sns.set_theme(style="whitegrid")
WINNER_COLOR = "#2e7d6e"
OTHER_COLOR = "#8faadc"


def _bar_comparison(results, metric_key, winner, title, ylabel, save_path):
    names = list(results.keys())
    values = [results[n][metric_key] for n in names]
    labels = [config.STAGE_MODEL_LABELS[n] for n in names]
    colors = [WINNER_COLOR if n == winner else OTHER_COLOR for n in names]

    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    bars = ax.bar(labels, values, color=colors)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}", ha="center", va="bottom", fontsize=9)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    plt.xticks(rotation=12, ha="right")
    fig.tight_layout()
    fig.savefig(save_path, dpi=140)
    plt.close(fig)


def _efficiency_scatter(results, metric_key, winner, metric_label, save_path):
    fig, ax = plt.subplots(figsize=(7, 5))
    for name, r in results.items():
        is_w = name == winner
        ax.scatter(r["training_time_seconds"], r[metric_key], s=420 if is_w else 180,
                   color=WINNER_COLOR if is_w else OTHER_COLOR, marker="*" if is_w else "o",
                   edgecolor="black", linewidth=0.6, zorder=3)
        ax.annotate(config.STAGE_MODEL_LABELS[name], (r["training_time_seconds"], r[metric_key]),
                    textcoords="offset points", xytext=(8, 6), fontsize=8.5)
    ax.set_xlabel("Training time (seconds, log scale) - lower is more efficient")
    ax.set_ylabel(metric_label)
    ax.set_title("Accuracy vs. training efficiency")
    ax.set_xscale("log")
    fig.tight_layout()
    fig.savefig(save_path, dpi=140)
    plt.close(fig)


def _training_time_bar(results, winner, stage_label, save_path):
    names = list(results.keys())
    values = [results[n]["training_time_seconds"] for n in names]
    labels = [config.STAGE_MODEL_LABELS[n] for n in names]
    colors = [WINNER_COLOR if n == winner else OTHER_COLOR for n in names]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    bars = ax.bar(labels, values, color=colors)
    for bar, v in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), f"{v:.1f}s",
                ha="center", va="bottom", fontsize=9)
    ax.set_yscale("log")
    ax.set_ylabel("Training time (seconds, log scale)")
    ax.set_title(f"{stage_label} - training time by model")
    plt.xticks(rotation=12, ha="right")
    fig.tight_layout()
    fig.savefig(save_path, dpi=140)
    plt.close(fig)


def generate_stage1_figures(stage1, figures_dir=None):
    figures_dir = figures_dir or config.FIGURES_DIR
    r, w = stage1["results"], stage1["winner"]
    _bar_comparison(r, "roc_auc", w, "Stage 1 - Anomaly Detection: ROC-AUC by model", "ROC-AUC",
                    figures_dir / "stage1_accuracy_comparison.png")
    _bar_comparison(r, "f1", w, "Stage 1 - Anomaly Detection: F1 by model", "F1",
                    figures_dir / "stage1_f1_comparison.png")
    _efficiency_scatter(r, "roc_auc", w, "ROC-AUC", figures_dir / "stage1_efficiency_scatter.png")
    _training_time_bar(r, w, "Stage 1", figures_dir / "stage1_training_time.png")


def generate_stage2_figures(stage2, figures_dir=None):
    figures_dir = figures_dir or config.FIGURES_DIR
    r, w = stage2["results"], stage2["winner"]
    _bar_comparison(r, "rmse", w, "Stage 2 - RUL Estimation: RMSE by model (days, lower is better)",
                    "RMSE (days)", figures_dir / "stage2_accuracy_comparison.png")
    _bar_comparison(r, "mae", w, "Stage 2 - RUL Estimation: MAE by model (days, lower is better)",
                    "MAE (days)", figures_dir / "stage2_mae_comparison.png")
    _efficiency_scatter(r, "rmse", w, "RMSE (days)", figures_dir / "stage2_efficiency_scatter.png")
    _training_time_bar(r, w, "Stage 2", figures_dir / "stage2_training_time.png")


def generate_stage3_figures(stage3, figures_dir=None):
    figures_dir = figures_dir or config.FIGURES_DIR
    r, w = stage3["results"], stage3["winner"]
    _bar_comparison(r, "f1_macro", w, "Stage 3 - Failure-Mode Classification: macro-F1 by model",
                    "Macro-F1", figures_dir / "stage3_accuracy_comparison.png")
    _bar_comparison(r, "accuracy", w, "Stage 3 - Failure-Mode Classification: accuracy by model",
                    "Accuracy", figures_dir / "stage3_accuracy_raw_comparison.png")
    _efficiency_scatter(r, "f1_macro", w, "Macro-F1", figures_dir / "stage3_efficiency_scatter.png")
    _training_time_bar(r, w, "Stage 3", figures_dir / "stage3_training_time.png")

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    for ax, name in zip(axes, r.keys()):
        cm = np.array(r[name]["confusion_matrix"])
        labels = r[name]["labels"]
        sns.heatmap(cm, annot=True, fmt="d", cmap="Blues", xticklabels=labels, yticklabels=labels,
                    ax=ax, cbar=False)
        title = config.STAGE_MODEL_LABELS[name] + ("  (WINNER)" if name == w else "")
        ax.set_title(title, fontsize=9.5)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual")
    fig.suptitle("Stage 3 - Confusion matrices across all three candidates")
    fig.tight_layout()
    fig.savefig(figures_dir / "stage3_confusion_matrices.png", dpi=140)
    plt.close(fig)


def generate_training_curves(stage1, stage2, stage3, figures_dir=None):
    figures_dir = figures_dir or config.FIGURES_DIR
    groups = [
        ("Stage 1", stage1["artifacts"], config.STAGE1_MODELS),
        ("Stage 2", stage2["artifacts"], config.STAGE2_MODELS),
        ("Stage 3", stage3["artifacts"], config.STAGE3_MODELS),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.4))
    for ax, (label, arts, names) in zip(axes, groups):
        for name in names:
            hist = arts[name].get("history")
            if not hist:
                continue
            ax.plot(hist["val_loss"], label=config.STAGE_MODEL_LABELS[name])
        ax.set_title(f"{label} - validation loss")
        ax.set_xlabel("Epoch")
        ax.set_ylabel("Val loss")
        ax.legend(fontsize=7.5)
    fig.tight_layout()
    fig.savefig(figures_dir / "training_curves.png", dpi=140)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Re-score full pump timelines with the WINNING model of each stage
# ---------------------------------------------------------------------------
def load_stage1_scorer(winner, feature_cols, models_dir=None):
    models_dir = models_dir or config.MODELS_DIR
    if winner == "isolation_forest":
        model = joblib.load(models_dir / "stage1_artifacts.joblib")["isolation_forest"]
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
    cls_map = {"cnn_lstm_reg": CNNLSTMRegressor, "gru_reg": GRURegressor, "transformer_reg": TransformerRegressor}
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
    model = CNNLSTMClassifier(n_features=len(feature_cols), n_classes=len(config.FAILURE_MODE_CLASSES),
                               multitask=(winner == "shared_multitask"))
    model.load_state_dict(torch.load(models_dir / f"stage3_{winner}.pt"))
    model.eval()

    def predict(X_seq, X_flat):
        with torch.no_grad():
            logits, _ = model(torch.from_numpy(X_seq))
            idx = torch.argmax(logits, dim=1).numpy()
        return np.array([IDX_TO_CLASS[i] for i in idx])
    return predict


def score_pump_with_winners(pump_id, winners: dict, variant: str = config.ACTIVE_VARIANT):
    """Run the three winning models over one pump's FULL timeline."""
    variant_dirs = config.get_variant_dirs(variant)
    models_dir = variant_dirs["models"]
    feature_cols = config.FEATURE_COLS[variant]
    df = data_loader.load_variant(variant)
    splits = data_loader.split_by_time(df)
    scaler = preprocessing.fit_scaler(splits["train"], feature_cols)

    pump_df = df[df.pump_id == pump_id]
    X_seq, X_flat, _, meta = preprocessing.build_windows(pump_df, feature_cols, scaler)
    if len(meta) == 0:
        return pd.DataFrame()

    out = meta.copy()
    out["anomaly_score"] = load_stage1_scorer(winners["stage1"], feature_cols, models_dir=models_dir)(X_seq, X_flat)
    out["RUL_days_predicted"] = load_stage2_predictor(winners["stage2"], feature_cols, models_dir=models_dir)(X_seq)
    out["failure_mode_predicted"] = load_stage3_predictor(winners["stage3"], feature_cols, models_dir=models_dir)(X_seq, X_flat)
    return out


def generate_pipeline_showcase_figures(stage1, stage2, stage3, figures_dir=None, variant: str = config.ACTIVE_VARIANT):
    figures_dir = figures_dir or config.FIGURES_DIR
    winners = {"stage1": stage1["winner"], "stage2": stage2["winner"], "stage3": stage3["winner"]}
    mode_colors = {"Normal": "#2ca02c", "Mechanical": "#ff7f0e", "Chemical": "#9467bd"}

    for pump_id in ["PUMP_02", "PUMP_03"]:
        scored = score_pump_with_winners(pump_id, winners, variant=variant)
        if scored.empty:
            continue
        fig, axes = plt.subplots(3, 1, figsize=(11, 9), sharex=True)
        axes[0].plot(scored["timestamp"], scored["anomaly_score"], color="#1f4e79", linewidth=1)
        axes[0].set_ylabel("Anomaly score")
        axes[0].set_title(f"Stage 1 winner: {config.STAGE_MODEL_LABELS[stage1['winner']]}  -  {pump_id} ({variant})")

        axes[1].plot(scored["timestamp"], scored["RUL_days"], label="Actual", color="#333333")
        axes[1].plot(scored["timestamp"], scored["RUL_days_predicted"], label="Predicted",
                     color="#d62728", alpha=0.8)
        axes[1].set_ylabel("RUL (days)")
        axes[1].legend()
        axes[1].set_title(f"Stage 2 winner: {config.STAGE_MODEL_LABELS[stage2['winner']]}")

        for mode, color in mode_colors.items():
            mask = (scored["failure_mode_predicted"] == mode).values
            axes[2].scatter(scored.loc[mask, "timestamp"], [1] * int(mask.sum()), color=color,
                            label=mode, s=10)
        axes[2].set_yticks([])
        axes[2].set_xlabel("Time")
        axes[2].legend(loc="upper left", ncol=3)
        axes[2].set_title(f"Stage 3 winner: {config.STAGE_MODEL_LABELS[stage3['winner']]}  -  predicted failure mode")
        fig.tight_layout()
        fig.savefig(figures_dir / f"final_pipeline_{pump_id}.png", dpi=140)
        plt.close(fig)


def generate_all_figures(results: dict, variant: str = config.ACTIVE_VARIANT):
    variant_dirs = config.get_variant_dirs(variant)
    figures_dir = variant_dirs["figures"]
    figures_dir.mkdir(parents=True, exist_ok=True)

    generate_stage1_figures(results["stage1"], figures_dir=figures_dir)
    generate_stage2_figures(results["stage2"], figures_dir=figures_dir)
    generate_stage3_figures(results["stage3"], figures_dir=figures_dir)
    generate_training_curves(results["stage1"], results["stage2"], results["stage3"], figures_dir=figures_dir)
    generate_pipeline_showcase_figures(results["stage1"], results["stage2"], results["stage3"],
                                       figures_dir=figures_dir, variant=variant)

    if variant == config.ACTIVE_VARIANT:
        config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        generate_stage1_figures(results["stage1"], figures_dir=config.FIGURES_DIR)
        generate_stage2_figures(results["stage2"], figures_dir=config.FIGURES_DIR)
        generate_stage3_figures(results["stage3"], figures_dir=config.FIGURES_DIR)
        generate_training_curves(results["stage1"], results["stage2"], results["stage3"], figures_dir=config.FIGURES_DIR)
        generate_pipeline_showcase_figures(results["stage1"], results["stage2"], results["stage3"],
                                           figures_dir=config.FIGURES_DIR, variant=variant)
