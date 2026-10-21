# B Fusion (`b_fusion`)

Owner: **Masimbula**

Fuses A1 and A2 data into a pump health state.

## Inputs
- A1/A2 measurements read from InfluxDB

## Outputs
- Fused health state written to InfluxDB

## Endpoints
Mounted at `/api/v1/b_fusion`.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Placeholder liveness check |

## Rules
- Do not import from other components; shared code goes in `app/shared/`.
- Only `router` is public.
