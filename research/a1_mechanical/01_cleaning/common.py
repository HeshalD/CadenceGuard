"""Shared paths and settings for the cleaning scripts."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
PROCESSED = DATA / "processed"
RESULTS = HERE / "results"

WIDE_FILE = PROCESSED / "a1_wide.csv.gz"
FLAGGED_FILE = PROCESSED / "a1_flagged.csv.gz"


def load_settings() -> dict:
    return json.loads((HERE / "settings.json").read_text(encoding="utf-8"))
