"""Shared paths for step 4a (bandwidth)."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROCESSED = HERE.parent / "data" / "processed"
RESULTS = HERE / "results"

WIDE_FILE = PROCESSED / "a1_wide.csv.gz"               # made by 01_cleaning/01_prepare.py
MODEL_TABLE = PROCESSED / "a1_model_table_v2.csv.gz"   # made by 01_cleaning/06_model_table_v2.py
