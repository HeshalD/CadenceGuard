# CadenceGuard: Component B (Data Fusion and Feature Engineering)

Turns raw pump, water-quality and weather data into one aligned, cleaned feature
set (including the Water Aggression Index and Pump Stress Index) for Component C (ML).

```
A1 / A2 sensors + weather -> InfluxDB raw tables -> [ Component B ] -> fused_features -> Component C
```

## Folder structure

| Folder | Contents |
|---|---|
| `backend/` | Streaming core: `pipeline.py` (processing functions), `run_pipeline.py` (live loop), `influx_io.py` (InfluxDB read/write), `replay_to_influx.py` (simulated live sensors), `baseline_stats.py`, `paths.py` |
| `data_prep/` | Data acquisition and the batch pipeline: `fetch_badulla_rainfall.py`, `generate_synthetic_v3.py`, `fuse_datasets.py`, `feature_engineering.py` |
| `frontend/` | `app.py`, the Streamlit dashboard |
| `tests/` | `test_influx.py`, a connection check |
| `data/` | CSVs, `baseline_stats.json`, `pipeline_state.json` (not committed) |
| `archive/` | Old script versions |

`.env` (InfluxDB token) sits in the project root and is never committed.

## Setup

```
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `.env` in the project root:

```
INFLUXDB_TOKEN=your-token-here
```

Start the InfluxDB 3 Core server in its own window and leave it running.

## Run order (always from the project root)

**1. Prepare the data (once)**

```
python data_prep\fetch_badulla_rainfall.py
python data_prep\generate_synthetic_v3.py
python data_prep\fuse_datasets.py
python data_prep\feature_engineering.py
python backend\baseline_stats.py
```

**2. Check the database connection**

```
python tests\test_influx.py
```

**3. Run the live pipeline (three windows)**

```
python backend\run_pipeline.py --from "2025-11-24"
python backend\replay_to_influx.py --start-day 97 --days 7
streamlit run frontend\app.py
```

Restart the pipeline later with `python backend\run_pipeline.py` (no `--from`); it resumes
from `data/pipeline_state.json`.

## Notes

- Indices use fixed baseline statistics (`data/baseline_stats.json`), so a row's score never changes as new data arrives.
- Rainfall is real (Open-Meteo, Badulla). Mechanical and water-quality data are synthetic until A1/A2 data is available; water quality responds to rainfall with a lag.
- `data_prep/` holds the batch version of the pipeline; `backend/` is the streaming version. Their outputs match apart from the indices, which differ slightly because the batch version uses whole-dataset statistics.
## Live mode (real InfluxDB 2, `live_v2`)

The default source is `replay_v3` (everything above, unchanged). `live_v2` reads the real A1/A2 data from
InfluxDB 2.x (Flux, through the SSH tunnel at `http://localhost:8087`) and writes its output to a separate
bucket. It never touches `data/pipeline_state.json`, `data/baseline_stats.json` or the synthetic CSVs;
everything lives under `data/live/`.

Environment (tokens only ever from environment variables):

```
INFLUX_TOKEN        read-only, raw bucket "pumps"
INFLUX_WRITE_TOKEN  read+write, output bucket only (needed for --write-influx)
INFLUX_READ_OUT_TOKEN  optional, for export_training_set.py (falls back to INFLUX_WRITE_TOKEN)
INFLUX_URL, INFLUX_ORG, INFLUX_BUCKET, INFLUX_OUT_BUCKET, PUMP_ID (test), SITE_ID (badulla)   optional
```

```
python tests\smoke_influx_v2.py                              read-only check (tunnel + token)
python backend\run_pipeline_live.py --once                   dry run: writes data\live\fused_features.csv only
python backend\build_baseline_from_influx.py --start ... --stop ...   real baseline from a healthy period
python backend\run_pipeline_live.py --write-influx           real run: also writes bucket fused_features
python backend\export_training_set.py --pump-id P1 --start ... --stop ... --out data\live\training.csv
streamlit run frontend\app.py                                choose "Live v2 (data/live)"
python -m pytest                                             unit tests (no network needed)
```

`python backend\run_pipeline.py --source live_v2` (or `DATA_SOURCE=live_v2`) starts the same live runner.
Output schema and training rules for Component C: `docs/OUTPUT_CONTRACT.md`.
