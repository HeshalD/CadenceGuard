# C Prediction (`c_prediction`)

Owner: **Sanjana**

Predicts failures / remaining useful life.

## Inputs
- B's fused output read from InfluxDB

## Outputs
- Predictions per pump

## Endpoints
Mounted at `/api/v1/c_prediction`.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Placeholder liveness check |

## Rules
- Do not import from other components; shared code goes in `app/shared/`.
- Only `router` is public.
