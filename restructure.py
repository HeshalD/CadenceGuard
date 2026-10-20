"""
restructure.py  --  one-time migration of the flat project folder into:

    backend/    streaming core (pipeline, run_pipeline, influx_io, replay, baseline_stats, paths)
    data_prep/  data acquisition + batch pipeline (rainfall, synthetic data, fuse, features)
    frontend/   Streamlit dashboard (app.py)
    tests/      connection tests
    data/       CSVs, baseline_stats.json, pipeline_state.json
    archive/    old script versions

Run from the PROJECT ROOT (the folder that contains run_pipeline.py):
    python restructure.py

Safe to re-run. Before changing anything it copies every .py and .json file
to _backup_flat/ (data CSVs are moved, not copied). The venv and .env are never touched.
Stop run_pipeline.py and the Streamlit app before running this.
"""

import re
import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()

MOVES = {
    "backend": ["pipeline.py", "run_pipeline.py", "influx_io.py",
                "replay_to_influx.py", "baseline_stats.py"],
    "data_prep": ["fetch_badulla_rainfall.py", "generate_synthetic_v3.py",
                  "fuse_datasets.py", "feature_engineering.py"],
    "frontend": ["app.py"],
    "tests": ["test_influx.py", "test_influx_safe.py"],
    "archive": ["generate_synthetic.py", "generate_synthetic_v2.py",
                "fuse_datasets_v2.py", "get_rainfall.py"],
}
DATA_FILES = ["*.csv", "baseline_stats.json", "pipeline_state.json"]

PATHS_PY = '''"""
paths.py  --  single place that knows where project folders are.
Every script imports DATA from here, so scripts work from any working directory.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
'''

DATA_IMPORT = "from paths import DATA\n"
SHIM = (
    "import sys\n"
    "from pathlib import Path\n"
    'sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))\n'
    "from paths import DATA\n"
)

# files that live in backend/ already have paths.py next to them
NEEDS_DATA_IMPORT = ["backend/pipeline.py", "backend/run_pipeline.py",
                     "backend/baseline_stats.py", "backend/replay_to_influx.py"]
# files in other folders need the sys.path shim to reach backend/paths.py
NEEDS_SHIM = ["data_prep/fetch_badulla_rainfall.py", "data_prep/generate_synthetic_v3.py",
              "data_prep/fuse_datasets.py", "data_prep/feature_engineering.py",
              "frontend/app.py"]


def csv(name):
    return (f'"{name}"', f'DATA / "{name}"')


PATCHES = {
    "backend/pipeline.py": [(
        'def load_baseline(path="baseline_stats.json"):\n    with open(path) as f:',
        'def load_baseline(path=None):\n    path = path or DATA / "baseline_stats.json"\n    with open(path) as f:')],
    "backend/run_pipeline.py": [
        ('STATE_FILE = "pipeline_state.json"', 'STATE_FILE = DATA / "pipeline_state.json"')],
    "backend/baseline_stats.py": [
        ('FUSED_CSV = "fused_dataset.csv"', 'FUSED_CSV = DATA / "fused_dataset.csv"'),
        ('OUTPUT_JSON = "baseline_stats.json"', 'OUTPUT_JSON = DATA / "baseline_stats.json"')],
    "backend/replay_to_influx.py": [
        ('MECH_CSV = "synthetic_mechanical.csv"', 'MECH_CSV = DATA / "synthetic_mechanical.csv"'),
        ('WATER_CSV = "synthetic_waterquality.csv"', 'WATER_CSV = DATA / "synthetic_waterquality.csv"'),
        ('RAIN_CSV = "badulla_rainfall_1year.csv"', 'RAIN_CSV = DATA / "badulla_rainfall_1year.csv"')],
    "backend/influx_io.py": [
        ("import os\nimport pandas as pd", "import os\nfrom pathlib import Path\nimport pandas as pd"),
        ("load_dotenv()\n", 'load_dotenv(Path(__file__).resolve().parent.parent / ".env")\n')],
    "data_prep/fetch_badulla_rainfall.py": [
        ('OUTPUT_CSV = "badulla_rainfall_1year.csv"', 'OUTPUT_CSV = DATA / "badulla_rainfall_1year.csv"')],
    "data_prep/generate_synthetic_v3.py": [
        ('RAINFALL_CSV = "badulla_rainfall_1year.csv"', 'RAINFALL_CSV = DATA / "badulla_rainfall_1year.csv"'),
        ('to_csv("synthetic_mechanical.csv"', 'to_csv(DATA / "synthetic_mechanical.csv"'),
        ('to_csv("synthetic_waterquality.csv"', 'to_csv(DATA / "synthetic_waterquality.csv"')],
    "data_prep/fuse_datasets.py": [
        ('RAINFALL_CSV = "badulla_rainfall_1year.csv"', 'RAINFALL_CSV = DATA / "badulla_rainfall_1year.csv"'),
        ('MECHANICAL_CSV = "synthetic_mechanical.csv"', 'MECHANICAL_CSV = DATA / "synthetic_mechanical.csv"'),
        ('WATERQUALITY_CSV = "synthetic_waterquality.csv"', 'WATERQUALITY_CSV = DATA / "synthetic_waterquality.csv"'),
        ('OUTPUT_CSV = "fused_dataset.csv"', 'OUTPUT_CSV = DATA / "fused_dataset.csv"')],
    "data_prep/feature_engineering.py": [
        ('INPUT_CSV = "fused_dataset.csv"', 'INPUT_CSV = DATA / "fused_dataset.csv"'),
        ('OUTPUT_CSV = "featured_dataset.csv"', 'OUTPUT_CSV = DATA / "featured_dataset.csv"')],
    "frontend/app.py": [
        ('STATE_FILE = "pipeline_state.json"', 'STATE_FILE = DATA / "pipeline_state.json"'),
        ('CSV_CANDIDATES = ["featured_dataset_batch.csv", "featured_dataset.csv"]',
         'CSV_CANDIDATES = [DATA / "featured_dataset_batch.csv", DATA / "featured_dataset.csv"]')],
}


def insert_before_first_import(text, block):
    """Insert `block` before the first top-level import (after the module docstring)."""
    start = 0
    if text.lstrip().startswith('"""'):
        first = text.index('"""')
        start = text.index('"""', first + 3) + 3
    match = re.compile(r"^(import |from )", re.M).search(text, start)
    if not match:
        return None
    return text[:match.start()] + block + "\n" + text[match.start():]


def main():
    if not (ROOT / "run_pipeline.py").exists() and not (ROOT / "backend" / "run_pipeline.py").exists():
        sys.exit("Run this from the project folder (the one that contains run_pipeline.py).")

    # 1. backup code + json
    backup = ROOT / "_backup_flat"
    if not backup.exists():
        backup.mkdir()
        for p in list(ROOT.glob("*.py")) + list(ROOT.glob("*.json")):
            shutil.copy2(p, backup / p.name)
        print(f"Backed up .py and .json files to {backup.name}/")

    # 2. folders + paths.py
    for folder in list(MOVES) + ["data"]:
        (ROOT / folder).mkdir(exist_ok=True)
    (ROOT / "backend" / "paths.py").write_text(PATHS_PY)

    # 3. move code
    print("\nMoving files:")
    for folder, names in MOVES.items():
        for name in names:
            src, dst = ROOT / name, ROOT / folder / name
            if src.exists():
                if dst.exists():
                    dst.unlink()
                shutil.move(str(src), str(dst))
                print(f"  moved   {name:<30} -> {folder}/")
            elif dst.exists():
                print(f"  already {name:<30} in {folder}/")

    # 4. move data
    for pattern in DATA_FILES:
        for src in ROOT.glob(pattern):
            dst = ROOT / "data" / src.name
            if dst.exists():
                dst.unlink()
            shutil.move(str(src), str(dst))
            print(f"  moved   {src.name:<30} -> data/")

    # 5. patch paths inside the moved files
    print("\nPatching file paths:")
    for rel in NEEDS_DATA_IMPORT + NEEDS_SHIM + ["backend/influx_io.py"]:
        path = ROOT / rel
        if not path.exists():
            print(f"  skip    {rel} (not found)")
            continue
        text = path.read_text()
        changed = False

        if rel != "backend/influx_io.py" and "from paths import DATA" not in text:
            block = DATA_IMPORT if rel in NEEDS_DATA_IMPORT else SHIM
            new_text = insert_before_first_import(text, block)
            if new_text is None:
                print(f"  WARNING {rel}: could not add the paths import")
            else:
                text, changed = new_text, True

        for old, new in PATCHES.get(rel, []):
            if old in text:
                text, changed = text.replace(old, new), True
            elif new not in text:
                print(f"  WARNING {rel}: expected text not found -> {old[:55]!r}")

        if changed:
            path.write_text(text)
        print(f"  {'patched' if changed else 'ok     '} {rel}")

    # 6. .gitignore
    gi = ROOT / ".gitignore"
    if gi.exists():
        lines = gi.read_text().splitlines()
        added = [x for x in ["_backup_flat/", "pipeline_state.json"] if x not in lines]
        if added:
            gi.write_text("\n".join(lines + added) + "\n")
            print(f"\n.gitignore: added {added}")

    print("\nDone. Run everything from the project root, for example:")
    print("  python backend\\run_pipeline.py --from \"2025-11-24\"")
    print("  streamlit run frontend\\app.py")


if __name__ == "__main__":
    main()