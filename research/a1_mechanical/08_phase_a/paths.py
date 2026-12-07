"""Shared paths for Phase A (bearing frequencies and frequency coverage)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results"
MODEL_TABLE = ROOT / "data" / "processed" / "a1_model_table_v2.csv.gz"
REGIMES_SUMMARY = ROOT / "02_isolation_forest" / "results" / "regimes_summary.md"
