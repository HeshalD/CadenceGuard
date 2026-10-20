"""
Cross-Variant Ablation Analysis for CadenceGuard / AquaGuard Component C.

Synthesizes results across Variant 1 (Mechanical Only), Variant 2 (Mechanical + Water Quality),
and Variant 3 (Fully Fused). Directly answers:
1. Did combining mechanical data with water quality improve prediction accuracy? (V1 -> V2)
2. Did the fully fused dataset actually cause an increase in prediction accuracy? (V2 -> V3)
"""

from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

from . import config

sns.set_theme(style="whitegrid")

VARIANT_COLORS = {
    "variant1": "#4575b4",  # Blue
    "variant2": "#74add1",  # Light Blue
    "variant3": "#2e7d6e",  # Aqua / Teal
}


def load_variant_results(variant: str) -> dict:
    """Load JSON and CSV results for a specific variant."""
    v_dirs = config.get_variant_dirs(variant)
    res_dir = v_dirs["results"]
    
    with open(res_dir / "stage1_comparison.json", encoding="utf-8") as f:
        s1 = json.load(f)
    with open(res_dir / "stage2_comparison.json", encoding="utf-8") as f:
        s2 = json.load(f)
    with open(res_dir / "stage3_comparison.json", encoding="utf-8") as f:
        s3 = json.load(f)
    with open(res_dir / "final_pipeline_selection.json", encoding="utf-8") as f:
        final_sel = json.load(f)
        
    summary_df = pd.read_csv(res_dir / "overall_comparison_summary.csv")
    return {
        "variant": variant,
        "stage1": s1,
        "stage2": s2,
        "stage3": s3,
        "selection": final_sel,
        "summary_df": summary_df,
    }


def analyze_cross_variant_ablation(all_variant_data: dict[str, dict] | None = None) -> dict:
    """Computes cross-variant metrics, comparisons, and writes synthesis files."""
    if all_variant_data is None:
        all_variant_data = {v: load_variant_results(v) for v in config.VARIANTS}

    # Ensure uniform 'selection' and 'overall' keys
    for var, v_data in all_variant_data.items():
        if "selection" not in v_data and "overall" in v_data:
            v_data["selection"] = v_data["overall"]
        elif "overall" not in v_data and "selection" in v_data:
            v_data["overall"] = v_data["selection"]

    # Aggregate overall DataFrame
    dfs = []
    for var, v_data in all_variant_data.items():
        df = v_data["summary_df"].copy()
        df["variant"] = var
        df["variant_label"] = config.VARIANT_LABELS[var]
        df["n_features"] = len(config.FEATURE_COLS[var])
        dfs.append(df)
    full_summary_df = pd.concat(dfs, ignore_index=True)
    full_summary_df.to_csv(config.CROSS_RESULTS_DIR / "cross_variant_summary.csv", index=False)

    # Detailed metrics comparison
    v1 = all_variant_data["variant1"]
    v2 = all_variant_data["variant2"]
    v3 = all_variant_data["variant3"]

    # Stage 1 Anomaly Detection comparison
    s1_comp = {}
    for m in config.STAGE1_MODELS:
        s1_comp[m] = {
            "name": config.STAGE_MODEL_LABELS[m],
            "v1_auc": v1["stage1"]["results"][m]["roc_auc"],
            "v2_auc": v2["stage1"]["results"][m]["roc_auc"],
            "v3_auc": v3["stage1"]["results"][m]["roc_auc"],
            "v1_f1": v1["stage1"]["results"][m]["f1"],
            "v2_f1": v2["stage1"]["results"][m]["f1"],
            "v3_f1": v3["stage1"]["results"][m]["f1"],
        }

    # Stage 2 RUL Estimation comparison
    s2_comp = {}
    for m in config.STAGE2_MODELS:
        rmse1 = v1["stage2"]["results"][m]["rmse"]
        rmse2 = v2["stage2"]["results"][m]["rmse"]
        rmse3 = v3["stage2"]["results"][m]["rmse"]
        mae1 = v1["stage2"]["results"][m]["mae"]
        mae2 = v2["stage2"]["results"][m]["mae"]
        mae3 = v3["stage2"]["results"][m]["mae"]
        
        # Percentage changes (negative means RMSE decreased = accuracy improved)
        pct_change_v1_to_v2 = ((rmse2 - rmse1) / rmse1) * 100.0 if rmse1 else 0.0
        pct_change_v2_to_v3 = ((rmse3 - rmse2) / rmse2) * 100.0 if rmse2 else 0.0
        pct_change_v1_to_v3 = ((rmse3 - rmse1) / rmse1) * 100.0 if rmse1 else 0.0
        
        s2_comp[m] = {
            "name": config.STAGE_MODEL_LABELS[m],
            "v1_rmse": rmse1,
            "v2_rmse": rmse2,
            "v3_rmse": rmse3,
            "v1_mae": mae1,
            "v2_mae": mae2,
            "v3_mae": mae3,
            "v1_to_v2_rmse_pct_change": pct_change_v1_to_v2,
            "v2_to_v3_rmse_pct_change": pct_change_v2_to_v3,
            "v1_to_v3_rmse_pct_change": pct_change_v1_to_v3,
            "v1_to_v2_improved": rmse2 < rmse1,
            "v2_to_v3_improved": rmse3 < rmse2,
        }

    # Stage 3 Failure Mode Classification comparison
    s3_comp = {}
    for m in config.STAGE3_MODELS:
        f1_1 = v1["stage3"]["results"][m]["f1_macro"]
        f1_2 = v2["stage3"]["results"][m]["f1_macro"]
        f1_3 = v3["stage3"]["results"][m]["f1_macro"]
        acc_1 = v1["stage3"]["results"][m]["accuracy"]
        acc_2 = v2["stage3"]["results"][m]["accuracy"]
        acc_3 = v3["stage3"]["results"][m]["accuracy"]

        s3_comp[m] = {
            "name": config.STAGE_MODEL_LABELS[m],
            "v1_macro_f1": f1_1,
            "v2_macro_f1": f1_2,
            "v3_macro_f1": f1_3,
            "v1_accuracy": acc_1,
            "v2_accuracy": acc_2,
            "v3_accuracy": acc_3,
            "v1_to_v2_f1_delta": f1_2 - f1_1,
            "v2_to_v3_f1_delta": f1_3 - f1_2,
            "v1_to_v2_improved": f1_2 > f1_1,
            "v2_to_v3_improved": f1_3 > f1_2,
        }

    # High-level Answers to Core Research Questions
    # Winner models across stages
    w_s2 = v3["selection"]["stage2"]["winner"]
    w_s3 = v3["selection"]["stage3"]["winner"]

    v1_to_v2_winner_s2_delta = s2_comp[w_s2]["v1_to_v2_rmse_pct_change"]
    v2_to_v3_winner_s2_delta = s2_comp[w_s2]["v2_to_v3_rmse_pct_change"]

    v1_to_v2_winner_s3_delta = s3_comp[w_s3]["v1_to_v2_f1_delta"]
    v2_to_v3_winner_s3_delta = s3_comp[w_s3]["v2_to_v3_f1_delta"]

    # Average RMSE across all Stage 2 models
    avg_rmse_v1 = float(np.mean([s2_comp[m]["v1_rmse"] for m in config.STAGE2_MODELS]))
    avg_rmse_v2 = float(np.mean([s2_comp[m]["v2_rmse"] for m in config.STAGE2_MODELS]))
    avg_rmse_v3 = float(np.mean([s2_comp[m]["v3_rmse"] for m in config.STAGE2_MODELS]))

    avg_f1_v1 = float(np.mean([s3_comp[m]["v1_macro_f1"] for m in config.STAGE3_MODELS]))
    avg_f2_v2 = float(np.mean([s3_comp[m]["v2_macro_f1"] for m in config.STAGE3_MODELS]))
    avg_f3_v3 = float(np.mean([s3_comp[m]["v3_macro_f1"] for m in config.STAGE3_MODELS]))

    answers = {
        "question_1_mechanical_plus_water_quality": {
            "description": "Did combining mechanical data with water quality improve prediction accuracy? (Variant 1 -> Variant 2)",
            "improved_stage1": bool(all(s1_comp[m]["v2_auc"] >= s1_comp[m]["v1_auc"] for m in config.STAGE1_MODELS)),
            "improved_stage2_avg": bool(avg_rmse_v2 < avg_rmse_v1),
            "improved_stage2_winner": bool(s2_comp[w_s2]["v1_to_v2_improved"]),
            "improved_stage3_avg": bool(avg_f2_v2 > avg_f1_v1),
            "improved_stage3_winner": bool(s3_comp[w_s3]["v1_to_v2_improved"]),
            "s2_avg_rmse_delta_days": avg_rmse_v2 - avg_rmse_v1,
            "s2_avg_rmse_pct_change": ((avg_rmse_v2 - avg_rmse_v1) / avg_rmse_v1) * 100.0,
            "s3_avg_macro_f1_delta": avg_f2_v2 - avg_f1_v1,
            "finding_summary": (
                "Adding water quality features (pH, turbidity, conductivity, flow, water aggression index) "
                f"changed average Stage 2 RMSE by {(avg_rmse_v2 - avg_rmse_v1):+.2f} days and Stage 3 Macro-F1 by {avg_f2_v2 - avg_f1_v1:+.3f}."
            ),
        },
        "question_2_fully_fused_benefit": {
            "description": "Did the fully fused dataset actually cause an increase in prediction accuracy? (Variant 2 -> Variant 3)",
            "improved_stage1": bool(all(s1_comp[m]["v3_auc"] >= s1_comp[m]["v2_auc"] for m in config.STAGE1_MODELS)),
            "improved_stage2_avg": bool(avg_rmse_v3 < avg_rmse_v2),
            "improved_stage2_winner": bool(s2_comp[w_s2]["v2_to_v3_improved"]),
            "improved_stage3_avg": bool(avg_f3_v3 > avg_f2_v2),
            "improved_stage3_winner": bool(s3_comp[w_s3]["v2_to_v3_improved"]),
            "s2_avg_rmse_delta_days": avg_rmse_v3 - avg_rmse_v2,
            "s2_avg_rmse_pct_change": ((avg_rmse_v3 - avg_rmse_v2) / avg_rmse_v2) * 100.0,
            "s3_avg_macro_f1_delta": avg_f3_v3 - avg_f2_v2,
            "finding_summary": (
                "Adding weather, rolling, and lag features (Variant 3) "
                f"changed average Stage 2 RMSE by {(avg_rmse_v3 - avg_rmse_v2):+.2f} days and Stage 3 Macro-F1 by {avg_f3_v3 - avg_f2_v2:+.3f}."
            ),
        },
    }

    ablation_payload = {
        "variants": {
            v: {
                "label": config.VARIANT_LABELS[v],
                "n_features": len(config.FEATURE_COLS[v]),
                "features": config.FEATURE_COLS[v],
                "winners": all_variant_data[v]["selection"],
            }
            for v in config.VARIANTS
        },
        "stage1_comparison": s1_comp,
        "stage2_comparison": s2_comp,
        "stage3_comparison": s3_comp,
        "answers": answers,
        "averages": {
            "stage2_avg_rmse": {"variant1": avg_rmse_v1, "variant2": avg_rmse_v2, "variant3": avg_rmse_v3},
            "stage3_avg_macro_f1": {"variant1": avg_f1_v1, "variant2": avg_f2_v2, "variant3": avg_f3_v3},
        },
    }

    with open(config.CROSS_RESULTS_DIR / "ablation_statistical_analysis.json", "w", encoding="utf-8") as f:
        json.dump(ablation_payload, f, indent=2)

    return ablation_payload


def generate_cross_variant_figures(ablation_payload: dict):
    """Generates cross-variant comparative figures."""
    config.CROSS_FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    
    # ---------------- 1. Stage 2 RMSE Cross-Variant Comparison ----------------
    s2 = ablation_payload["stage2_comparison"]
    models = config.STAGE2_MODELS
    x = np.arange(len(models))
    width = 0.25

    fig, ax = plt.subplots(figsize=(9, 5.5))
    v1_vals = [s2[m]["v1_rmse"] for m in models]
    v2_vals = [s2[m]["v2_rmse"] for m in models]
    v3_vals = [s2[m]["v3_rmse"] for m in models]

    b1 = ax.bar(x - width, v1_vals, width, label="Variant 1: Mechanical (7 feat)", color="#4575b4")
    b2 = ax.bar(x, v2_vals, width, label="Variant 2: Mech + Water (12 feat)", color="#74add1")
    b3 = ax.bar(x + width, v3_vals, width, label="Variant 3: Fully Fused (23 feat)", color="#2e7d6e")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}d", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5)

    ax.set_ylabel("RMSE in Days (Lower is Better)", fontsize=11)
    ax.set_title("Stage 2 - RUL Estimation Accuracy Across Variants", fontsize=13, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([config.STAGE_MODEL_LABELS[m] for m in models], fontsize=10)
    ax.legend(frameon=True)
    fig.tight_layout()
    fig.savefig(config.CROSS_FIGURES_DIR / "cross_variant_stage2_rmse.png", dpi=140)
    plt.close(fig)

    # ---------------- 2. Stage 3 Macro-F1 Cross-Variant Comparison ----------------
    s3 = ablation_payload["stage3_comparison"]
    models_s3 = config.STAGE3_MODELS
    x3 = np.arange(len(models_s3))

    fig, ax = plt.subplots(figsize=(9, 5.5))
    v1_f1 = [s3[m]["v1_macro_f1"] for m in models_s3]
    v2_f1 = [s3[m]["v2_macro_f1"] for m in models_s3]
    v3_f1 = [s3[m]["v3_macro_f1"] for m in models_s3]

    b1 = ax.bar(x3 - width, v1_f1, width, label="Variant 1: Mechanical (7 feat)", color="#4575b4")
    b2 = ax.bar(x3, v2_f1, width, label="Variant 2: Mech + Water (12 feat)", color="#74add1")
    b3 = ax.bar(x3 + width, v3_f1, width, label="Variant 3: Fully Fused (23 feat)", color="#2e7d6e")

    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.annotate(f"{h:.2f}", xy=(bar.get_x() + bar.get_width() / 2, h),
                        xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5)

    ax.set_ylabel("Macro-F1 Score (Higher is Better)", fontsize=11)
    ax.set_title("Stage 3 - Failure-Mode Classification Across Variants", fontsize=13, fontweight="bold")
    ax.set_xticks(x3)
    ax.set_xticklabels([config.STAGE_MODEL_LABELS[m] for m in models_s3], fontsize=10)
    ax.legend(frameon=True)
    fig.tight_layout()
    fig.savefig(config.CROSS_FIGURES_DIR / "cross_variant_stage3_macro_f1.png", dpi=140)
    plt.close(fig)

    # ---------------- 3. Stage 1 Anomaly Detection ROC-AUC ----------------
    s1 = ablation_payload["stage1_comparison"]
    models_s1 = config.STAGE1_MODELS
    x1 = np.arange(len(models_s1))

    fig, ax = plt.subplots(figsize=(9, 5))
    v1_auc = [s1[m]["v1_auc"] for m in models_s1]
    v2_auc = [s1[m]["v2_auc"] for m in models_s1]
    v3_auc = [s1[m]["v3_auc"] for m in models_s1]

    ax.bar(x1 - width, v1_auc, width, label="Variant 1", color="#4575b4")
    ax.bar(x1, v2_auc, width, label="Variant 2", color="#74add1")
    ax.bar(x1 + width, v3_auc, width, label="Variant 3", color="#2e7d6e")

    ax.set_ylabel("ROC-AUC Score", fontsize=11)
    ax.set_ylim(0, 1.15)
    ax.set_title("Stage 1 - Anomaly Detection ROC-AUC Across Variants", fontsize=13, fontweight="bold")
    ax.set_xticks(x1)
    ax.set_xticklabels([config.STAGE_MODEL_LABELS[m] for m in models_s1], fontsize=10)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(config.CROSS_FIGURES_DIR / "cross_variant_stage1_roc_auc.png", dpi=140)
    plt.close(fig)

    # ---------------- 4. Feature Count vs Accuracy / Complexity Curve ----------------
    feat_counts = [len(config.FEATURE_COLS[v]) for v in config.VARIANTS]
    avg_rmse = [ablation_payload["averages"]["stage2_avg_rmse"][v] for v in config.VARIANTS]
    avg_f1 = [ablation_payload["averages"]["stage3_avg_macro_f1"][v] for v in config.VARIANTS]

    fig, (ax_r, ax_f) = plt.subplots(1, 2, figsize=(12, 4.8))
    ax_r.plot(feat_counts, avg_rmse, marker="o", color="#d73027", linewidth=2.5, markersize=8)
    for fc, r in zip(feat_counts, avg_rmse):
        ax_r.annotate(f"{r:.1f}d", (fc, r), textcoords="offset points", xytext=(0, 8), ha="center", fontweight="bold")
    ax_r.set_xlabel("Number of Input Features", fontsize=11)
    ax_r.set_ylabel("Average Stage 2 RMSE (days, lower is better)", fontsize=11)
    ax_r.set_title("Feature Count vs RUL RMSE", fontsize=12, fontweight="bold")
    ax_r.set_xticks(feat_counts)
    ax_r.set_xticklabels(["V1 (7)", "V2 (12)", "V3 (23)"])

    ax_f.plot(feat_counts, avg_f1, marker="s", color="#1a9850", linewidth=2.5, markersize=8)
    for fc, f in zip(feat_counts, avg_f1):
        ax_f.annotate(f"{f:.3f}", (fc, f), textcoords="offset points", xytext=(0, 8), ha="center", fontweight="bold")
    ax_f.set_xlabel("Number of Input Features", fontsize=11)
    ax_f.set_ylabel("Average Stage 3 Macro-F1 (higher is better)", fontsize=11)
    ax_f.set_title("Feature Count vs Failure-Mode F1", fontsize=12, fontweight="bold")
    ax_f.set_xticks(feat_counts)
    ax_f.set_xticklabels(["V1 (7)", "V2 (12)", "V3 (23)"])

    fig.tight_layout()
    fig.savefig(config.CROSS_FIGURES_DIR / "cross_variant_feature_dimension_impact.png", dpi=140)
    plt.close(fig)
