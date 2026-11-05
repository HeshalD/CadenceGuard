# Component B pipeline (data fusion and feature engineering)

Turns raw pump, water-quality and weather data into one aligned, cleaned feature
set (including the Water Aggression Index and Pump Stress Index) for Component C (ML).

```
A1 / A2 sensors + weather -> InfluxDB raw tables -> [ Component B ] -> fused_features -> Component C
```

This folder is a **standalone worker**. It is not imported by the FastAPI app and has its own
dependencies. The API in the parent folder (`../router.py`) only reads what this pipeline writes
to the `fused_features` bucket, and the dashboard shows it at `/dashboard/b-fusion`.

## Folder structure

| Folder | Contents |
|---|---|
| `streaming/` | Streaming core: `pipeline.py` (processing functions), `run_pipeline.py` (live loop), `run_pipeline_live.py` (live_v2 runner), `influx_io.py` / `influx_v2_io.py` / `influx_v2_writer.py` (InfluxDB read/write), `replay_to_influx.py` (simulated live sensors), `baseline_stats.py`, `build_baseline_from_influx.py`, `export_training_set.py`, `paths.py`, `output_schema.json` |
| `data_prep/` | Data acquisition and the batch pipeline: `fetch_badulla_rainfall.py`, `fetch_recent_weather.py`, `generate_synthetic_v4.py`, `fuse_datasets.py`, `feature_engineering.py`, `load_synthetic_to_local_influx.py` |
| `tests/` | Unit tests (`test_live_*.py`, no network) and connection smoke checks |
| `data/` | `baseline_stats.json` (committed); CSVs, `pipeline_state.json` and `live/` are generated and gitignored |
| `archive/` | Old script versions |

The Streamlit dashboard (`frontend/app.py`) has been replaced by the React page at
`/dashboard/b-fusion` (`frontend/src/modules/b-fusion/`).

## Setup

Run everything **from this folder** (`backend/app/components/b_fusion/pipeline`):

```
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

The replay mode (InfluxDB 3 Core) reads `INFLUXDB_TOKEN` from a `.env` in this folder
(gitignored). Start the InfluxDB 3 Core server in its own window and leave it running.

## Run order

**1. Prepare the data (once)**

```
python data_prep\fetch_badulla_rainfall.py
python data_prep\generate_synthetic_v4.py
python data_prep\fuse_datasets.py
python data_prep\feature_engineering.py
python streaming\baseline_stats.py
```

**2. Check the database connection**

```
python tests\test_influx.py
```

**3. Run the replay pipeline (two windows)**

```
python streaming\run_pipeline.py --from "2025-11-24"
python streaming\replay_to_influx.py --start-day 97 --days 7
```

Restart the pipeline later with `python streaming\run_pipeline.py` (no `--from`); it resumes
from `data/pipeline_state.json`.

## Live mode (real InfluxDB 2, `live_v2`)

The default source is `replay_v3`. `live_v2` reads the real A1/A2 data from InfluxDB 2.x
(Flux, through the SSH tunnel at `http://localhost:8087`) and writes its output to a separate
bucket. It never touches `data/pipeline_state.json`, `data/baseline_stats.json` or the synthetic
CSVs; everything lives under `data/live/`. **This is the mode the dashboard shows.**

Environment (read from the shell only, never from `.env`; tokens are never printed):

```
INFLUX_TOKEN           read-only, raw bucket "pumps"
INFLUX_WRITE_TOKEN     read+write, output bucket only (needed for --write-influx)
INFLUX_READ_OUT_TOKEN  optional, for export_training_set.py (falls back to INFLUX_WRITE_TOKEN)
INFLUX_URL, INFLUX_ORG, INFLUX_BUCKET, INFLUX_OUT_BUCKET, PUMP_ID (test), SITE_ID (badulla)   optional
```

```
python tests\smoke_influx_v2.py                              read-only check (tunnel + token)
python streaming\run_pipeline_live.py --once                 dry run: writes data\live\fused_features.csv only
python streaming\build_baseline_from_influx.py --start ... --stop ...   real baseline from a healthy period
python streaming\run_pipeline_live.py --write-influx         real run: also writes bucket fused_features
python streaming\export_training_set.py --pump-id P1 --start ... --stop ... --out data\live\training.csv
python -m pytest                                             unit tests (no network needed)
```

`python streaming\run_pipeline.py --source live_v2` (or `DATA_SOURCE=live_v2`) starts the same live runner.

When the pipeline runs on the same machine as the API, the dashboard's Pipeline tab also shows
the resume point from `data/live/pipeline_state_live.json`.

Output schema and training rules for Component C: [`docs/components/b_fusion.md`](../../../../../docs/components/b_fusion.md).

## Notes

- Indices use fixed baseline statistics (`data/baseline_stats.json`), so a row's score never changes as new data arrives.
- Rainfall is real (Open-Meteo, Badulla). In replay mode, mechanical and water-quality data are synthetic; water quality responds to rainfall with a lag.
- `data_prep/` holds the batch version of the pipeline; `streaming/` is the streaming version. Their outputs match apart from the indices, which differ slightly because the batch version uses whole-dataset statistics.
