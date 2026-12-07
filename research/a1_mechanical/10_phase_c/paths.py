"""Shared paths for Phase C (two-condition comparison, offline slice)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
MODEL_TABLE = ROOT / "data" / "processed" / "a1_model_table_v2.csv.gz"
FLAGGED_V2 = ROOT / "data" / "processed" / "a1_flagged_v2.csv.gz"
IF_SCORES = ROOT / "data" / "processed" / "a1_if_scores.csv.gz"
BANDWIDTH_DIR = ROOT / "04_bandwidth"
BANDWIDTH_SCRIPT = BANDWIDTH_DIR / "01_message_sizes.py"
BANDWIDTH_SUMMARY = BANDWIDTH_DIR / "results" / "summary.md"
