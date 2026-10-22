# A2 (water quality) MQTT contract, v1

Node `a2`, same envelope and topic tree as A1. Source of truth: `include/mqtt_config.h`, `include/a2_payload.h`.

## Topics
| Topic | Direction | QoS | Retained | Payload |
|---|---|---|---|---|
| `nwsdb/badulla/test/a2/telemetry` | node -> broker | 0 (PubSubClient cannot publish QoS 1) | no | telemetry JSON, every 30 s |
| `nwsdb/badulla/test/a2/status` | node -> broker | 1 | yes | `{"v":1,"status":"online"}` on connect; Last Will `{"v":1,"status":"offline"}` |

Pattern: `nwsdb/{site}/{pump_id}/{node}/{telemetry|status}`. `pump_id` stays `test` until calibration is real, so placeholder data stays out of the healthy-baseline data. Client ID `a2_test`, user `a2_pump01`, persistent session (cleanSession=false), plain TCP `192.168.8.50:1883`.

## Envelope (all messages: telemetry)
| Key | Type | Meaning |
|---|---|---|
| `v` | int | contract version, `1` |
| `site`, `pump_id`, `node`, `type` | string | `badulla`, `test`, `a2`, `telemetry` |
| `ts` | string | ISO-8601 UTC with ms and `Z`, from NTP, **end of the 30 s window** |
| `seq` | int | +1 per telemetry message, resets to 0 on reboot |
| `up_s` | int | seconds since boot |
| `data` | object | flat, see below |

## Rules (what Telegraf/Influx can rely on)
- `data` is **flat**: no nested objects, no arrays, no strings.
- A failed or uncalibrated value is **omitted**: never `null`, never `0`.
- Numbers are numbers, flags are JSON booleans, and a key never changes between number and boolean.
- **Numeric formatting:** the firmware does not force a decimal point, so a numeric value may print as `2048` in one message and `2048.4` in the next. **Consumers must treat every numeric key as floating point**, except these always-integral keys: `window_s`, `samples`, `*_n`, `flow_pulses`, `seq`, `up_s`.
- Nothing is published before NTP has synced (time > 1700000000). Windows that close before sync are discarded; sampling continues.
- No offline buffering beyond a 3-message queue. Detect gaps with `ts` and `seq`. If the queue is full the newest message is dropped (so `seq` skips).

## Aggregation
30 readings (1 per second; each is the average of 10 ADC samples). Per analog sensor the mean of the **valid** readings only. A reading is valid when raw is strictly between 5 and 4090 and 0 < mV <= 3300. A sensor window is valid when at least **60%** of its readings were valid (18 of 30). Sensors are judged independently.

## `data` keys
| Key | Type | Unit | Sent | Omitted when |
|---|---|---|---|---|
| `window_s` | int | s | always | never (nominal window, 30) |
| `samples` | int | count | always | never (readings taken in the window) |
| `ph_raw`, `turbidity_raw`, `tds_raw` | float | ADC counts (12-bit) | per sensor | sensor window not valid |
| `ph_mv`, `turbidity_mv`, `tds_mv` | float | mV | per sensor | sensor window not valid |
| `ph_n`, `turbidity_n`, `tds_n` | int | count | always | never (valid readings used) |
| `ph_valid`, `turbidity_valid`, `tds_valid` | bool | | always | never |
| `ph_calibrated`, `turbidity_calibrated`, `tds_calibrated` | bool | | always | never (`false` for now) |
| `ph` | float | pH | only if calibrated | uncalibrated, or `ph_valid` false |
| `turbidity_ntu` | float | NTU | only if calibrated | uncalibrated, or `turbidity_valid` false |
| `tds_ppm` | float | ppm | only if calibrated | uncalibrated, or `tds_valid` false |
| `flow_pulses` | int | pulses per window | always | never (raw sum, may be 0) |
| `flow_valid` | bool | | always | never (true if >= 60% of the window's readings were taken) |
| `flow_calibrated` | bool | | always | never (true only with a K-factor) |
| `flow_lpm` | float | L/min | only if calibrated | no K-factor, or `flow_valid` false. **0.0 is a real value**: flow was measured and there were no pulses |

Calibrated values are computed from the window-mean mV. Until real two-point calibrations exist (`A2_CALIBRATION_ENABLED` in `include/a2_calibration.h`), `ph`, `turbidity_ntu`, `tds_ppm` and `flow_lpm` are never sent.

## Worked example (uncalibrated, current state)
```json
{"v":1,"site":"badulla","pump_id":"test","node":"a2","type":"telemetry",
 "ts":"2026-10-18T15:30:30.000Z","seq":42,"up_s":1260,
 "data":{"window_s":30,"samples":30,
  "ph_raw":2048.4,"ph_mv":1650.2,"ph_n":30,"ph_valid":true,"ph_calibrated":false,
  "turbidity_raw":1500.1,"turbidity_mv":1208.9,"turbidity_n":30,"turbidity_valid":true,"turbidity_calibrated":false,
  "tds_raw":900,"tds_mv":725.3,"tds_n":30,"tds_valid":true,"tds_calibrated":false,
  "flow_pulses":0,"flow_valid":true,"flow_calibrated":false}}
```
Same message with a failed pH sensor (only 12 of 30 valid): `ph_raw` and `ph_mv` disappear, `"ph_n":12,"ph_valid":false` remain, other sensors unchanged.

Calibrated example (future): the same plus `"ph":7.214` after `ph_calibrated`, `"turbidity_ntu"`, `"tds_ppm"` and `"flow_lpm"` after their flags.

Example above uses `900` for `tds_raw` because an integral mean prints without a decimal point (see Rules).

## Payload size (measured by the native test, worst case)
| Case | Bytes |
|---|---|
| Uncalibrated, longest values, max-width `seq`/`up_s`/`flow_pulses` | 510 |
| Fully calibrated (adds `ph`, `turbidity_ntu`, `tds_ppm`, `flow_lpm`), same worst case | 582 |
| Typical uncalibrated example above | 482 |
| Limit: `MQTT_BUFFER_SIZE` 1024 minus 5 B header, 2 B topic length, 31 B topic | 986 |

The firmware drops (and logs) any message that would not fit.
