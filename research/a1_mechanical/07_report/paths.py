"""Shared paths for step 5 (final report and figures)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROCESSED = ROOT / "data" / "processed"
FIGURES = HERE / "figures"

FLAGGED = PROCESSED / "a1_flagged_v2.csv.gz"
MODEL_TABLE = PROCESSED / "a1_model_table_v2.csv.gz"

CLEANING = ROOT / "01_cleaning" / "results" / "summary_v2.md"
REGIMES = ROOT / "02_isolation_forest" / "results" / "regimes_summary.md"
IF_SUMMARY = ROOT / "02_isolation_forest" / "results" / "summary.md"
GATE = ROOT / "03_gate_tests" / "results" / "summary.md"
BANDWIDTH = ROOT / "04_bandwidth" / "results" / "summary.md"
LIME_SUMMARY = ROOT / "06_explanations" / "results" / "summary.md"
LIME_ALARMS = ROOT / "06_explanations" / "results" / "alarm_explanations.csv"
THRESHOLD_CSV = ROOT / "06_explanations" / "results" / "threshold_comparison.csv"
