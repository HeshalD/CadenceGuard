# Step 4a: bytes sent by the A1 node

Application-layer MQTT bytes (header + topic + payload). Telemetry sizes are estimates
rebuilt from the stored values; raw capture and cloud diagnostic sizes are arithmetic from
firmware constants. Nothing here was measured on the wire.

## Telemetry messages (node to Pi gateway, every 30 s)
- Messages in the main period: 42,897
- Messages per local day: median 2,418, minimum 1, maximum 2,862 (a full day at 30 s is 2,880)

| Estimate | Payload per message | On the wire per message |
|---|---:|---:|
| Lower bound | 1,762 B | 1,798 B |
| Upper bound | 1,778 B | 1,814 B |

Bounds: lower = whole numbers written without '.0', exponents without padding, counters `seq` and `up_s` with 1 and 1 digit. Upper = number text as stored, counters with 6 and 7 digits.

## Raw captures (node to Pi gateway, every 5 min; not in the export)
- Messages per capture: 19
- Bytes per capture on the wire: 66,969 (66.97 kB)
- Captures per day: 288

| Channel | Samples per capture | Bytes per sample | Data per capture |
|---|---:|---:|---:|
| accel_x | 1,500 | 4 | 6,000 B |
| accel_y | 1,500 | 4 | 6,000 B |
| accel_z | 1,500 | 4 | 6,000 B |
| ae | 5,000 | 2 | 10,000 B |
| current | 1,500 | 4 | 6,000 B |
| mic | 16,000 | 2 | 32,000 B |

## Cloud diagnostics (node to cloud broker, 1 Hz; not in the export)

| Estimate | Payload | On the wire (before TLS) |
|---|---:|---:|
| lower | 96 B | 127 B |
| example | 111 B | 143 B |
| upper | 125 B | 157 B |

## Scenarios on the link to the Pi gateway (bytes per day, full duty)

| Scenario | Lower | Upper | Per hour (mid) |
|---|---:|---:|---:|
| S1 as deployed: telemetry every 30 s + raw capture every 5 min | 24.47 MB | 24.51 MB | 1.02 MB |
| S2 telemetry only (raw captures off) | 5.18 MB | 5.23 MB | 216.77 kB |
| S4 baseline: every channel continuously at full rate | 5.07 GB | 5.07 GB | 211.41 MB |

S3 (simulation): telemetry sent only when total_std is above 0.8919 g (99th percentile of training messages, as step 3), no raw capture, no heartbeat.

| Split | Messages passed cleaning | Gate opens | Share | S3 bytes per day (lower to upper) |
|---|---:|---:|---:|---:|
| train | 7,839 | 79 | 1.01% | 52.19 kB to 52.66 kB |
| tune | 2,743 | 8 | 0.29% | 15.11 kB to 15.24 kB |
| test | 6,111 | 3 | 0.05% | 2.54 kB to 2.57 kB |

## Reduction factors (ratio of bytes per day, using the range of each scenario)

| Comparison | Factor (lowest to highest) |
|---|---:|
| S4 baseline / S1 as deployed | 207 to 207 |
| S4 baseline / S2 telemetry only | 971 to 980 |
| S2 telemetry only / S1 as deployed | 0.21 to 0.21 |
| S2 / S3 on train messages | 98 to 100 |
| S2 / S3 on tune messages | 340 to 346 |
| S2 / S3 on test messages | 2,019 to 2,055 |

## Sensitivity of the baseline: which channels are sent continuously

| Raw baseline | Bytes per day | Baseline / S2 telemetry only | Baseline / S1 as deployed |
|---|---:|---:|---:|
| all six channels (S4) | 5.07 GB | 971 to 980 | 207 to 207 |
| without the microphone | 2.27 GB | 435 to 439 | 93 to 93 |
| accelerometer, 3 axes | 1.05 GB | 201 to 203 | 43 to 43 |
| accelerometer, 1 axis | 349.93 MB | 67 to 68 | 14 to 14 |

## Raw share of the as-deployed traffic
- Raw captures are 79% to 79% of S1.

## Cloud link (bytes per day, before TLS)
- 86,400 messages per day: 10.97 MB to 13.56 MB

## Settings
```json
{
  "gate_percentile": 99.0,
  "gate_threshold_g": 0.8919311000100528,
  "seq_digits": [
    1,
    6
  ],
  "up_s_digits": [
    1,
    7
  ],
  "chunk_max": 4096,
  "frame_header": 21,
  "channels": {
    "accel_x": [
      1000,
      1.5,
      4
    ],
    "accel_y": [
      1000,
      1.5,
      4
    ],
    "accel_z": [
      1000,
      1.5,
      4
    ],
    "ae": [
      5000,
      1.0,
      2
    ],
    "current": [
      1000,
      1.5,
      4
    ],
    "mic": [
      16000,
      1.0,
      2
    ]
  }
}
```
