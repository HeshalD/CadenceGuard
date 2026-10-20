"""Export precomputed winning-model outputs for the frontend dashboards."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .frontend_scoring import score_pump_with_winners


def _alert_level(score: float, s1_threshold: float, rul: float | None = None) -> str:
    if score < s1_threshold:
        return "Normal"
    if (rul is not None and rul <= 7.0) or score >= 20.0:
        return "Critical" if (rul is not None and rul <= 7.0) else "Warning"
    if score >= 8.0 or (rul is not None and rul <= 20.0):
        return "Warning"
    return "Watch"


def _number(value):
    return None if pd.isna(value) else float(value)


def build_frontend_payload(variant: str = config.ACTIVE_VARIANT, selection: dict | None = None) -> dict:
    """Run the selected pipeline once for a specific variant and return browser-ready JSON data."""
    variant_dirs = config.get_variant_dirs(variant)
    results_dir = variant_dirs["results"]

    if selection is None:
        with open(results_dir / "final_pipeline_selection.json", encoding="utf-8") as stream:
            selection = json.load(stream)

    winners = {key: selection[key]["winner"] for key in ("stage1", "stage2", "stage3")}

    try:
        with open(results_dir / "stage1_comparison.json", encoding="utf-8") as stream:
            s1_info = json.load(stream)
            stage1_winner = s1_info["winner"]
            s1_threshold = float(s1_info["results"][stage1_winner].get("threshold", 0.6))
    except Exception:
        s1_threshold = 0.6

    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "active_variant": variant,
        "variant_label": config.VARIANT_LABELS.get(variant, variant),
        "models": {
            key: {"id": name, "label": config.STAGE_MODEL_LABELS[name]}
            for key, name in winners.items()
        },
        "pumps": {},
    }

    for pump_id in ["PUMP_01", "PUMP_02", "PUMP_03", "PUMP_04"]:
        scored = score_pump_with_winners(pump_id, winners, variant=variant)
        if scored.empty:
            payload["pumps"][pump_id] = {"latest": None, "timeline": []}
            continue

        timeline = []
        for row in scored.itertuples(index=False):
            score = float(row.anomaly_score)
            rul_val = _number(row.RUL_days)
            al = _alert_level(score, s1_threshold, rul_val)
            mode = "Normal" if al == "Normal" else str(row.failure_mode_predicted)
            timeline.append(
                {
                    "t": str(row.timestamp),
                    "h": score,
                    "al": al,
                    "rul_predicted": _number(row.RUL_days_predicted),
                    "rul_actual": rul_val,
                    "mode": mode,
                }
            )

        latest = timeline[-1]
        payload["pumps"][pump_id] = {
            "latest": {
                "timestamp": latest["t"],
                "anomaly_score": latest["h"],
                "rul_predicted": latest["rul_predicted"],
                "rul_actual": latest["rul_actual"],
                "failure_mode_predicted": latest["mode"],
                "alert_level": latest["al"],
            },
            "timeline": timeline,
        }

    return payload


def export_frontend_data(variant: str = config.ACTIVE_VARIANT, output_path=None) -> dict:
    payload = build_frontend_payload(variant=variant)
    if output_path is None:
        target_path = config.FRONTEND_DATA_DIR / f"app_data_{variant}.json"
    else:
        target_path = Path(output_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with open(target_path, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
    print(f"Frontend data exported for {variant} to {target_path}")

    # If this is the active variant or default, also update app_data.json
    if variant == config.ACTIVE_VARIANT:
        with open(config.FRONTEND_DATA_PATH, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False)
        print(f"Default frontend data mirrored to {config.FRONTEND_DATA_PATH}")

    return payload


def export_all_frontend_data() -> dict[str, dict]:
    payloads = {}
    for var in config.VARIANTS:
        payloads[var] = export_frontend_data(variant=var)

    # Also build a cross-variant summary payload for the frontend
    try:
        with open(config.CROSS_RESULTS_DIR / "ablation_statistical_analysis.json", encoding="utf-8") as f:
            ablation_stats = json.load(f)
    except Exception:
        ablation_stats = {}

    cross_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "variants": config.VARIANTS,
        "ablation_stats": ablation_stats,
    }
    with open(config.FRONTEND_DATA_DIR / "cross_variant_data.json", "w", encoding="utf-8") as f:
        json.dump(cross_payload, f, indent=2)
    print(f"Cross-variant frontend payload exported to {config.FRONTEND_DATA_DIR / 'cross_variant_data.json'}")

    return payloads


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", type=str, default="all", help="variant1, variant2, variant3, or all")
    parser.add_argument("--output", type=str, help="Optional output JSON path")
    args = parser.parse_args()

    if args.variant == "all":
        export_all_frontend_data()
    else:
        export_frontend_data(variant=args.variant, output_path=config.PROJECT_ROOT / args.output if args.output else None)

