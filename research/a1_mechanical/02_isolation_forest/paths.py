"""Shared paths for step 2."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROCESSED = HERE.parent / "data" / "processed"
RESULTS = HERE / "results"

MODEL_TABLE = PROCESSED / "a1_model_table_v2.csv.gz"   # made by 01_cleaning/06_model_table_v2.py
FLAGGED = PROCESSED / "a1_flagged_v2.csv.gz"           # made by 01_cleaning/04_flag_v2.py
SCORES_FILE = PROCESSED / "a1_if_scores.csv.gz"        # local only (.gitignore covers *.csv.gz)
