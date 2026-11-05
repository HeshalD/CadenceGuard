"""
paths.py  --  single place that knows where project folders are.
Every script imports DATA from here, so scripts work from any working directory.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
