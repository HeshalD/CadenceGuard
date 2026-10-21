# A2 Water Quality (`a2_water_quality`)

Owner: **Heshal**

Water-quality signals from the A2 node.

## Inputs
- MQTT -> Telegraf -> InfluxDB (nwsdb/{site}/{pump_id}/a2/#)

## Outputs
- Water-quality features per pump

## Endpoints
Mounted at `/api/v1/a2_water_quality`.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Placeholder liveness check |

## Rules
- Do not import from other components; shared code goes in `app/shared/`.
- Only `router` is public.
