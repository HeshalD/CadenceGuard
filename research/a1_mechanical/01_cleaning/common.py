"""Shared paths and settings for the cleaning scripts."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
PROCESSED = DATA / "processed"
RESULTS = HERE / "results"

WIDE_FILE = PROCESSED / "a1_wide.csv.gz"
FLAGGED_FILE = PROCESSED / "a1_flagged.csv.gz"
FLAGGED_V2_FILE = PROCESSED / "a1_flagged_v2.csv.gz"


def load_settings(name: str = "settings.json") -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))
