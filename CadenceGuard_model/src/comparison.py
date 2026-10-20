"""
Runs the full comparative analysis: all three candidate models for all three
stages, saves per-model metrics, per-model test-set predictions (for the
dashboard), and a final summary naming the winner at each stage.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import config
from .stage1 import run_stage1_comparison
from .stage2 import run_stage2_comparison
from .stage3 import run_stage3_comparison


def _save_json(obj, path):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2, default=str)


def run_full_comparison(variant: str = config.ACTIVE_VARIANT, verbose: bool = True) -> dict:
    variant_dirs = config.get_variant_dirs(variant)
    results_dir = variant_dirs["results"]

    stage1 = run_stage1_comparison(variant=variant, verbose=verbose)
    stage2 = run_stage2_comparison(variant=variant, verbose=verbose)
    stage3 = run_stage3_comparison(variant=variant, verbose=verbose)

    # ---------------- Stage 1 outputs ----------------
    s1_json = {
        "variant": variant,
        "stage": "stage1_anomaly_detection",
        "current_pick": config.STAGE1_CURRENT_PICK,
        "winner": stage1["winner"],
        "results": stage1["results"],
    }
    _save_json(s1_json, results_dir / "stage1_comparison.json")

    meta1 = stage1["windows"]["test"]["meta"][["pump_id", "timestamp", "anomaly_label", "failure_mode_label"]].copy()
    for name in config.STAGE1_MODELS:
        meta1[f"{name}_score"] = stage1["artifacts"][name]["test_score"]
        thr = stage1["results"][name]["threshold"]
        meta1[f"{name}_alert"] = (meta1[f"{name}_score"] >= thr).astype(int)
    meta1.to_csv(results_dir / "stage1_test_predictions.csv", index=False)

    # ---------------- Stage 2 outputs ----------------
    s2_json = {
        "variant": variant,
        "stage": "stage2_rul_estimation",
        "current_pick": config.STAGE2_CURRENT_PICK,
        "winner": stage2["winner"],
        "results": stage2["results"],
    }
    _save_json(s2_json, results_dir / "stage2_comparison.json")

    meta2 = stage2["windows"]["test"]["meta"][["pump_id", "timestamp", "RUL_days"]].copy()
    for name in config.STAGE2_MODELS:
        meta2[f"{name}_pred"] = stage2["artifacts"][name]["y_pred"]
    meta2.to_csv(results_dir / "stage2_test_predictions.csv", index=False)

    # ---------------- Stage 3 outputs ----------------
    s3_json = {
        "variant": variant,
        "stage": "stage3_failure_mode_classification",
        "current_pick": config.STAGE3_CURRENT_PICK,
        "winner": stage3["winner"],
        "results": stage3["results"],
    }
    _save_json(s3_json, results_dir / "stage3_comparison.json")

    meta3 = stage3["windows"]["test"]["meta"][["pump_id", "timestamp", "failure_mode_label"]].copy()
    for name in config.STAGE3_MODELS:
        meta3[f"{name}_pred"] = stage3["artifacts"][name]["pred_labels"]
    meta3.to_csv(results_dir / "stage3_test_predictions.csv", index=False)

    # ---------------- Overall summary ----------------
    def efficiency_row(stage_name, results, current_pick, winner, primary_key, primary_label, higher_is_better):
        rows = []
        for name, r in results.items():
            rows.append({
                "variant": variant,
                "stage": stage_name, "model": name, "label": config.STAGE_MODEL_LABELS[name],
                "is_current_pick": name == current_pick, "is_winner": name == winner,
                "primary_metric_name": primary_label, "primary_metric_value": r[primary_key],
                "training_time_seconds": r["training_time_seconds"],
                "n_parameters": r["n_parameters"],
                "inference_latency_ms_per_window": r["inference_latency_ms_per_window"],
            })
        return rows

    summary_rows = []
    summary_rows += efficiency_row("Stage 1 - Anomaly Detection", stage1["results"], config.STAGE1_CURRENT_PICK,
                                    stage1["winner"], "roc_auc", "ROC-AUC", True)
    summary_rows += efficiency_row("Stage 2 - RUL Estimation", stage2["results"], config.STAGE2_CURRENT_PICK,
                                    stage2["winner"], "rmse", "RMSE (days)", False)
    summary_rows += efficiency_row("Stage 3 - Failure-Mode Classification", stage3["results"], config.STAGE3_CURRENT_PICK,
                                    stage3["winner"], "f1_macro", "Macro-F1", True)
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(results_dir / "overall_comparison_summary.csv", index=False)

    overall = {
        "active_variant": variant,
        "variant_label": config.VARIANT_LABELS[variant],
        "stage1": {"current_pick": config.STAGE1_CURRENT_PICK, "winner": stage1["winner"],
                   "winner_changed": stage1["winner"] != config.STAGE1_CURRENT_PICK,
                   "decided_by": stage1["selection"]["decided_by"],
                   "tied_candidates": stage1["selection"]["tied_candidates"]},
        "stage2": {"current_pick": config.STAGE2_CURRENT_PICK, "winner": stage2["winner"],
                   "winner_changed": stage2["winner"] != config.STAGE2_CURRENT_PICK,
                   "decided_by": stage2["selection"]["decided_by"],
                   "tied_candidates": stage2["selection"]["tied_candidates"]},
        "stage3": {"current_pick": config.STAGE3_CURRENT_PICK, "winner": stage3["winner"],
                   "winner_changed": stage3["winner"] != config.STAGE3_CURRENT_PICK,
                   "decided_by": stage3["selection"]["decided_by"],
                   "tied_candidates": stage3["selection"]["tied_candidates"]},
    }
    _save_json(overall, results_dir / "final_pipeline_selection.json")

    # If this is the active variant, also mirror to root outputs/results
    if variant == config.ACTIVE_VARIANT:
        _save_json(s1_json, config.RESULTS_DIR / "stage1_comparison.json")
        meta1.to_csv(config.RESULTS_DIR / "stage1_test_predictions.csv", index=False)
        _save_json(s2_json, config.RESULTS_DIR / "stage2_comparison.json")
        meta2.to_csv(config.RESULTS_DIR / "stage2_test_predictions.csv", index=False)
        _save_json(s3_json, config.RESULTS_DIR / "stage3_comparison.json")
        meta3.to_csv(config.RESULTS_DIR / "stage3_test_predictions.csv", index=False)
        summary_df.to_csv(config.RESULTS_DIR / "overall_comparison_summary.csv", index=False)
        _save_json(overall, config.RESULTS_DIR / "final_pipeline_selection.json")

    if verbose:
        print(f"\n{'=' * 70}\nFINAL SELECTION ({variant})\n{'=' * 70}")
        for stage_key, label in [("stage1", "Stage 1"), ("stage2", "Stage 2"), ("stage3", "Stage 3")]:
            s = overall[stage_key]
            changed = " (changed from current pick!)" if s["winner_changed"] else " (confirms current pick)"
            by = f" [decided by {s['decided_by']}]" if s["decided_by"] == "efficiency" else ""
            print(f"  {label}: {config.STAGE_MODEL_LABELS[s['winner']]}{changed}{by}")

    return {
        "variant": variant,
        "stage1": stage1,
        "stage2": stage2,
        "stage3": stage3,
        "overall": overall,
        "summary_df": summary_df,
    }


def run_all_variants(verbose: bool = True) -> dict[str, dict]:
    all_results = {}
    for var in config.VARIANTS:
        if verbose:
            print(f"\n\n{'#' * 75}\n# RUNNING PIPELINE FOR {var.upper()} - {config.VARIANT_LABELS[var]}\n{'#' * 75}")
        all_results[var] = run_full_comparison(variant=var, verbose=verbose)
    return all_results

