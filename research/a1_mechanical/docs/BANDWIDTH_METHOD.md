# A1 bandwidth method and evidence (step 4a)

Version: step 4a, run 2026-12-05 on the exported telemetry (`CLEANING_METHOD.md`) and the firmware in `firmware/a1fw/` (repository main as read on 2026-12-05)
Status: Exploratory. Telemetry sizes are estimates rebuilt from stored values. Raw capture and cloud diagnostic sizes are arithmetic from firmware constants. Nothing was measured on the wire.

## 1. How to read this report

This report follows the same rules as `CLEANING_METHOD.md`. Every item has one status:

| Status | Meaning |
|---|---|
| A: Supported | Follows from the firmware code, a documented protocol rule or arithmetic. The stated limit of the claim still applies |
| B: Empirical | Observed or estimated from this export. It has no independent measurement |
| C: Not justified | A chosen number with no adequate evidence |
| D: Declared design choice | A choice made for a stated purpose, written down before the results that depend on it, with a sensitivity analysis. It is not evidence that the choice is correct |

"Bytes" means application-layer MQTT bytes: MQTT header, topic and payload. TCP/IP, WiFi, TLS, keep-alive and reconnect traffic are not counted.

## 2. What step 4a asks

The proposal's research question is whether processing on the device, instead of sending raw data, reduces bandwidth without losing accuracy (objectives O1 to O6; benchmark of about 1000 times from the literature). Step 4a asks, with the data we have:
1. How many bytes does the node send per day in its present form?
2. How large is a raw-transmission baseline, and how large is the ratio?
3. What would a gate save, if the node sent features only when the gate opens?

## 3. What was measured and what was not

| Item | Source | Status |
|---|---|---|
| Telemetry message size (every 30 s) | Rebuilt from the stored values and the firmware's JSON layout | B |
| Raw capture size (every 5 min) | Arithmetic from firmware constants. The captures are not in the export | A (arithmetic), with the assumption that every capture is full |
| Cloud diagnostic size (1 Hz) | Documented example message plus bounds. Not in the export | B |
| MQTT header size | MQTT 3.1.1 PUBLISH at QoS 0: 1 byte, 1 to 3 bytes of remaining length, 2 bytes of topic length, the topic | A |
| Raw baseline | Defined by us (section 4.4) | D |
| Gate scenario | Simulation (section 4.5) | D |
| "Healthy versus anomalous" bytes | Cannot be measured: no pump log and no anomalous period | not available |

## 4. Method

### 4.1 Telemetry message (status B)

The firmware writes one JSON object every 30 s (`main.cpp`, `buildTelemetryPayload`): a fixed envelope (`v`, `site`, `pump_id`, `node`, `type`, `ts`, `seq`, `up_s`) and a `data` object that holds one key per feature. A feature that could not be computed is omitted, never written as 0. The timestamp has a fixed length of 24 characters (`ntp_time.h`).

The size of each of the 42,897 main-period messages is rebuilt as: envelope + sum over the features present of (key length + 3 + number text length) + commas. The number text is the stored text. The stored values have at most 10 significant digits and nine decimals at most, which agrees with the digit limit of the JSON library the firmware uses (ArduinoJson, "up to 9 decimal places" [1]). We therefore treat the stored text as the text that was sent. This is an inference, not a check.

Two things the export cannot show are bounded, not guessed:
- How the library writes whole numbers and small exponents (for example `248` or `248.0`, `1.6e-5` or `1.6e-05`).
- How many digits the counters `seq` and `up_s` have. They count 30 s messages and seconds since boot. The bounds are 1 to 6 digits for `seq` (below 347 days) and 1 to 7 digits for `up_s` (below 115 days).

### 4.2 Raw captures (status A, with one assumption)

Every 5 minutes the firmware publishes a capture of six channels (`raw_capture_config.h`, `raw_capture.h`, `main.cpp`). Each channel is split into frames with a 21-byte header and at most 4,096 bytes per message. The arithmetic assumes that the ring buffers hold the full window at capture time, so each capture has the full sample count. If a buffer is short, the capture is smaller.

### 4.3 Cloud diagnostics (status B)

A second, independent publisher sends one small JSON message per second to a cloud broker over TLS (`cloud_diag.h`). The size comes from the documented example message with a lower and an upper bound built from the field formats. TLS overhead is not counted.

### 4.4 Raw baseline (status D)

Baseline S4: every channel sent continuously at its sampling rate, in the same formats and framing as the raw captures (accelerometer float32 at 1,000 Hz for three axes, acoustic emission uint16 at 5,000 Hz, current float32 at 1,000 Hz, microphone int16 at 16,000 Hz). This is our definition. The proposal describes its baseline only as "unprocessed sensor readings at a fixed rate", and names a 2 Hz reference from other work. The 2 Hz case was not computed, because the bytes at 2 Hz depend on which readings are sent. Section 6.3 shows how much the answer depends on the choice.

### 4.5 Gate scenario S3 (status D, simulation)

S3 assumes the node would send a telemetry message only when the substitute gate of step 3 opens (`total_std` above the 99th percentile of the training messages, 0.8919 g; `GATE_TEST_METHOD.md`). It sends no raw captures and no heartbeat. The current firmware does not do this: it sends every message. The gate counts come from the 16,693 messages that passed cleaning, by split. A real system would also need a heartbeat and a status message, which S3 leaves out.

## 5. Results

### 5.1 Telemetry (node to Pi gateway)

| Estimate | Payload per message | On the wire per message |
|---|---:|---:|
| Lower bound | 1,762 B | 1,798 B |
| Upper bound | 1,778 B | 1,814 B |

The main period holds 42,897 messages. Messages per local day: median 2,418, minimum 1, maximum 2,862. A full day at 30 s is 2,880, so the node delivered about 84% of the possible messages on the median day. The minimum of 1 is a partial first or last day.

### 5.2 Raw captures (node to Pi gateway)

| Channel | Samples per capture | Bytes per sample | Data per capture |
|---|---:|---:|---:|
| accel_x, y, z (each) | 1,500 | 4 | 6,000 B |
| ae | 5,000 | 2 | 10,000 B |
| current | 1,500 | 4 | 6,000 B |
| mic | 16,000 | 2 | 32,000 B |

One capture is 19 messages and 66,969 bytes on the wire (data 66,000 B, 399 B of frame headers, 570 B of MQTT headers). There are 288 captures per day.

### 5.3 Cloud diagnostics (node to cloud broker)

| Estimate | Payload | On the wire (before TLS) |
|---|---:|---:|
| Lower | 96 B | 127 B |
| Documented example | 111 B | 143 B |
| Upper | 125 B | 157 B |

There are 86,400 messages per day, which is 10.97 to 13.56 MB per day before TLS.

### 5.4 Scenarios on the link to the Pi (bytes per day at full duty)

| Scenario | Lower | Upper |
|---|---:|---:|
| S1 as deployed: telemetry every 30 s + raw capture every 5 min | 24.47 MB | 24.51 MB |
| S2 telemetry only (raw captures off) | 5.18 MB | 5.23 MB |
| S4 baseline: all six channels continuously | 5.07 GB | 5.07 GB |

Raw captures are 79% of the as-deployed traffic (S1). Together with the cloud link (10.97 to 13.56 MB per day), the node sends about 35 to 38 MB per day in its present form, which is about 1.1 GB in 30 days. Delivery gaps make the real figure lower (section 5.1).

### 5.5 Gate simulation (S3)

Threshold 0.8919 g (99th percentile of training total_std).

| Split | Messages passed cleaning | Gate opens | Share | S3 bytes per day |
|---|---:|---:|---:|---:|
| train | 7,839 | 79 | 1.01% | 52.2 to 52.7 kB |
| tune | 2,743 | 8 | 0.29% | 15.1 to 15.2 kB |
| test | 6,111 | 3 | 0.05% | 2.54 to 2.57 kB |

### 5.6 Ratios

| Comparison | Factor |
|---|---:|
| S4 baseline / S1 as deployed | 207 |
| S4 baseline / S2 telemetry only | 971 to 980 |
| S2 telemetry only / S1 as deployed | 0.21 |
| S2 / S3 on train messages | 98 to 100 |
| S2 / S3 on tune messages | 340 to 346 |
| S2 / S3 on test messages | 2,019 to 2,055 |

### 5.7 Sensitivity of the baseline

| Raw baseline | Bytes per day | Baseline / S2 | Baseline / S1 |
|---|---:|---:|---:|
| all six channels (S4) | 5.07 GB | 971 to 980 | 207 |
| without the microphone | 2.27 GB | 435 to 439 | 93 |
| accelerometer, 3 axes | 1.05 GB | 201 to 203 | 43 |
| accelerometer, 1 axis | 349.93 MB | 67 to 68 | 14 |

## 6. What the results support

1. In its present form the node sends about 24.5 MB per day to the Pi, of which 79% are the 5-minute raw captures (status A and B). The features alone are about 5.2 MB per day.
2. Against a baseline that sends every channel at full rate, the feature stream is smaller by a factor of about 970 to 980 (status D for the baseline). This is the same order as the 1000 times used as a benchmark in the proposal.
3. The factor depends on the baseline. With only the three accelerometer axes as the raw baseline, it is about 200. With one axis, about 67. A statement of the factor has to name the baseline (section 5.7).
4. A gate on total vibration size would, in this data, have sent 1.01%, 0.29% and 0.05% of messages on the train, tune and test days. This reduces the feature stream by 98 to 2,055 times, depending on the split.

## 7. What the results do not support

- They do not show a measured bandwidth. Telemetry sizes are estimated, and raw capture and cloud sizes are arithmetic.
- They do not say that the 1000 times benchmark was reproduced. The baseline here is our own definition. The benchmark comes from other work with a different baseline.
- They do not show that a gate keeps what matters. S3 counts bytes only. Step 3 found that the gate plus Isolation Forest alarmed on 3.3% of windows at a tenfold amplitude rise (`GATE_TEST_METHOD.md`), so the byte saving comes with an unknown detection cost.
- The spread of the gate share (1.01% to 0.05%) comes from the test days being quieter than the training days, not from a property of the gate. The test figure rests on 3 messages.
- They say nothing about healthy versus anomalous operation. There is no pump log and no anomalous period.
- They do not cover the physical link. The proposal states that pump rooms have mobile signal only. The export does not show which hop uses mobile data. If only the Pi to cloud hop uses it, what the Pi forwards decides the cost, and that is not known here.

## 8. Open problems

1. The raw captures are not in the export. Their real size depends on how full the buffers are and on whether any chunk was lost (the firmware has no store-and-forward).
2. The telemetry text was not seen. The number format, the exponent format and the counter digits are bounded, not known. A capture of one real message on the Pi (for example with `mosquitto_sub`) would settle it.
3. TCP/IP, WiFi and TLS overhead are not counted. On the cloud link, each one-second message of about 100 bytes travels in its own TLS record, which adds a per-message cost. This was not estimated.
4. The baseline needs a definition agreed with the supervisors. The proposal's 2 Hz reference was not computed.
5. S3 leaves out a heartbeat, a status message and any triggered raw capture. A real design needs all three.
6. What the Pi forwards to the cloud is unknown.

## 9. Wording for the thesis

Bytes sent by the node were estimated from the firmware's message layout and the stored telemetry values, not measured on the wire. In its present form the node sends a feature message every 30 s (about 1.8 kB) and a 19-message raw capture every 5 minutes (about 67 kB), about 24.5 MB per day to the gateway, of which 79% are raw captures, and about 11 to 14 MB per day of diagnostics to a cloud broker. Against a baseline that sends all six channels continuously at full rate, the feature stream is smaller by a factor of about 970 to 980; with only the three accelerometer axes as the baseline the factor is about 200. A simulated gate on total vibration size would have sent 0.05% to 1.01% of messages, depending on the data split. These figures count application-layer MQTT bytes only, exclude network and TLS overhead, and say nothing about detection performance.

## References

1. ArduinoJson documentation, "How to configure the serialization of floats?" (up to 9 decimal places, no trailing zeros). https://arduinojson.org/v6/how-to/configure-the-serialization-of-floats/ (page for version 6; the firmware uses version 7, which was not checked separately)

Firmware evidence: `firmware/a1fw/src/main.cpp` (`buildTelemetryPayload`, `captureTask`), `include/raw_capture.h`, `include/raw_capture_config.h`, `include/config.h`, `include/mqtt_config.h`, `include/mqtt_transport.h`, `include/cloud_diag.h`, `include/ntp_time.h`, and `docs/A1_SYSTEM_SPEC.md`.

## 10. Reproduce

From `research/a1_mechanical/04_bandwidth` with the project environment:

```
..\..\..\.venv\Scripts\python 01_message_sizes.py
```

Expected: telemetry payload 1,762 to 1,778 B; 66,969 B and 19 messages per capture; S1 24.47 to 24.51 MB per day; S4 5.07 GB per day; gate shares 1.01%, 0.29% and 0.05%. The output is `results/summary.md`. It needs `a1_wide.csv.gz` and `a1_model_table_v2.csv.gz`.
