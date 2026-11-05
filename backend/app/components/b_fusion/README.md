# B Fusion (`b_fusion`)

Owner: **Masimbula**

Fuses A1 (mechanical), A2 (water quality) and weather data into 5-minute feature rows,
including the Water Aggression Index (WAI) and Pump Stress Index (PSI), for Component C.

## Layout

| Path | What it is |
|------|------------|
| `pipeline/` | The fusion pipeline itself: a standalone worker with its own `requirements.txt` and tests. It reads A1/A2 from InfluxDB and writes the `fused_features` bucket. See [`pipeline/README.md`](pipeline/README.md). |
| `router.py`, `service.py`, `queries.py`, `schemas.py` | Read-only API over `fused_features` for the dashboard (`/dashboard/b-fusion`). |
| `tests/` | API tests (mocked InfluxDB). |

The API never imports from `pipeline/`. The two only share the bucket, plus the pipeline's
resume-point file (`pipeline/data/live/pipeline_state_live.json`), which the API reports when
it exists.

Output contract for Component C: [`docs/components/b_fusion.md`](../../../../docs/components/b_fusion.md).

## Endpoints

Mounted at `/api/v1/b_fusion`. Uses `INFLUX_READ_TOKEN` and `INFLUX_FUSED_BUCKET` (default `fused_features`).

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness check |
| GET | `/window?pump_id=&fv=&hours=72` | The charted fields at 5-minute resolution for the `hours` (1–168) before the newest bin written for that pump and feature version (default: newest `fv`). Columnar; absent values are `null`, never 0. Also lists the feature versions, data sources and pipeline resume point. |
| GET | `/table?pump_id=&fv=&hours=72&limit=30` | The newest `limit` rows (1–200) with every field, newest first. |

## Rules
- Do not import from other components; shared code goes in `app/shared/`.
- Only `router` is public.
