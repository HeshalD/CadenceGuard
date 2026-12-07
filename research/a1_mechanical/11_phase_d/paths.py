"""Shared paths for Phase D (explanation layer and current channel, offline slice)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
MODEL_TABLE = ROOT / "data" / "processed" / "a1_model_table_v2.csv.gz"
WIDE = ROOT / "data" / "processed" / "a1_wide.csv.gz"
IF_SCORES = ROOT / "data" / "processed" / "a1_if_scores.csv.gz"
LIME_ALARMS = ROOT / "06_explanations" / "results" / "alarm_explanations.csv"
