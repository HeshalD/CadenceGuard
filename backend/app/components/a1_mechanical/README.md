# A1 Mechanical (`a1_mechanical`)

Owner: **Heshal**

Vibration / motor / mechanical health signals from the A1 node.

## Inputs
- MQTT -> Telegraf -> InfluxDB (nwsdb/{site}/{pump_id}/a1/#)

## Outputs
- Mechanical health features per pump

## Endpoints
Mounted at `/api/v1/a1_mechanical`.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Placeholder liveness check |

## Rules
- Do not import from other components; shared code goes in `app/shared/`.
- Only `router` is public.
