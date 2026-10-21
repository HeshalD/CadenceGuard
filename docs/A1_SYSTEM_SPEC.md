# CadenceGuard A1 — System Specification

Reverse-engineered from `firmware/a1fw/` (all source and headers read; credential files `mqtt_secrets.h` / `secrets_cloud.h` were **not** read). Several files cite things that are **not in this repo**: the Pi handoff doc, the gateway contract, `export_and_reference.py`, `feature_extraction.py`, `host_test/`, and the Telegraf/Influx side. Statements about those are inferences from code comments.

> `firmware/a1fw/README.md` is stale (it still describes 20 kHz AE, current at ~2 kHz, and "no analysis"). Use this document as the baseline instead.

---

## 1. What A1 is

A1 ("Mechanical Sensing") is an ESP32-S3 sensor node for pump condition monitoring. Site: `badulla` (NWSDB). It:

1. **Acquires** five sensor channels continuously into PSRAM ring buffers.
2. **Extracts features** on-device every 30 s.
3. **Publishes** features (30 s) and raw waveforms (5 min) over MQTT to a Raspberry Pi gateway on the LAN.
4. **Publishes live diagnostics** at 1 Hz to a separate cloud broker over TLS.

Nothing is persisted on the device (no SD/flash logging, no store-and-forward).

## 2. Hardware

Board: ESP32-S3-WROOM-1-N16R8 DevKitC-1 (16 MB flash, 8 MB Octal PSRAM).

| Channel | Part | Interface | Pin(s) | Rate |
|---|---|---|---|---|
| Accelerometer | MPU6050 (0x68) | I2C 400 kHz, FIFO | SDA 8, SCL 9 | 1000 Hz, ±8 g (4096 LSB/g) |
| Acoustic emission | Piezo | ADC1_CH0, 12-bit, 12 dB | GPIO1 | 5000 Hz |
| Motor current | SCT-013 | ADC1_CH1, 12-bit | GPIO2 | 5000 Hz → avg ×5 → 1000 Hz |
| Microphone | INMP441 | I2S0 RX, 32-bit slot, left | WS 15, SCK 16, SD 17 | 16000 Hz |
| Temperature | DS18B20 | OneWire | GPIO18 | every 5 s |

Defined in `include/config.h`.

## 3. Toolchain

- PlatformIO, Arduino framework on the **pioarduino** fork (release 55.03.30). The official registry pins arduino-esp32 2.0.17 (IDF 4.4), which lacks `esp_adc/adc_oneshot.h`; pioarduino gives arduino-esp32 3.x / IDF 5.x. Deliberate choice.
- `board_build.arduino.memory_type = qio_opi`; flags `-D BOARD_HAS_PSRAM -D CORE_DEBUG_LEVEL=1`.
- Libs: OneWire, DallasTemperature ^3.11, PubSubClient ^2.8, ArduinoJson ^7 (v7 `JsonDocument` API).
- Serial monitor 115200, upload 921600.
- Bring-up flags: `-D DISABLE_ADC`, `-D DISABLE_MIC` (isolate which subsystem disturbs the I2C bus).
- `.gitignore` excludes `include/mqtt_secrets.h` and `include/secrets_cloud.h`. Only `secrets_cloud.h.example` (`CHANGE_ME`) is committed. No example exists for `mqtt_secrets.h`; from usage it must define `WIFI_SSID`, `WIFI_PASSWORD`, `MQTT_USERNAME`, `MQTT_PASSWORD`.

## 4. Source layout

Header-only, all included into one translation unit (`src/main.cpp`). **Include order matters**: `feature_task.h` needs the ring-buffer globals declared above it; `cloud_diag.h` must follow `feature_task.h` and the temperature globals.

| File | Responsibility |
|---|---|
| `config.h` | Pins, sample rates, ring capacities, decimation |
| `ring_buffer.h` | Mutex-guarded PSRAM circular buffer template |
| `mpu6050_fifo.h` | MPU6050 FIFO driver with recovery logic |
| `a1_features.h` | Pure C++ feature math, no Arduino dependency (compiles on a PC) |
| `feature_config.h` | Feature interval and window lengths |
| `feature_task.h` | Feature task, `FeatureSet`, `featuresToJson()` |
| `mqtt_config.h` | Broker IP/port, site/pump/node IDs, topics, heartbeat, NTP servers |
| `mqtt_transport.h` | WiFi + MQTT (plain TCP) connection manager |
| `ntp_time.h` | NTP sync check, ISO-8601 UTC formatter |
| `raw_capture_config.h`, `raw_capture.h` | Raw capture config, binary frame format, chunker |
| `cloud_diag.h` | Independent TLS publisher to the cloud broker |
| `isrg_root_x1.h` | Let's Encrypt root CA PEM |

## 5. Runtime architecture

`setup()`: allocate ring buffers (halt on failure) → I2C + MPU6050 → ADC timer → I2S → spawn tasks. `loop()` deletes itself.

| Task | Core | Prio | Stack | Period | Job |
|---|---|---|---|---|---|
| accel | 1 | 5 | 4096 | 50 ms | Drain MPU FIFO → accelX/Y/Z |
| mic | 1 | 5 | 4096 | blocking `i2s_read` | Scale/clip → micSamples |
| mqtt | 0 | 3 | 6144 | 1 s | WiFi/MQTT upkeep, 30 s telemetry |
| monitor | 0 | 2 | 4096 | 50 ms | Serial commands, 5 s stats |
| capture | 0 | 2 | 6144 | 5 min | Raw waveform publish |
| feature | 0 | 1 | 6144 | 30 s | Feature extraction |
| temp | 0 | 1 | 2048 | 5 s | DS18B20 |
| cloud_diag | 0 | 1 | 10240 | 100 ms poll / 1 s publish | TLS diagnostics |

AE + current sampling is **not a task**: an `esp_timer` periodic callback every 200 µs (5 kHz) calls `adc_oneshot_read` twice and pushes to `aeRaw` and the current accumulator. 20 kHz was tried and tripped the task watchdog (starved IDLE0 on core 0); going higher needs the continuous DMA ADC driver (`adc_continuous.h`), untried.

### 5.1 Ring buffers (`ring_buffer.h`)

PSRAM (`MALLOC_CAP_SPIRAM`), falling back to internal RAM.

- `push()` uses a zero-timeout mutex take: if locked, the sample is **dropped and counted** (`droppedByLock`). Producers never block.
- `popLatest(dst, n)` copies the newest n samples oldest-first, non-destructive, waits up to 50 ms for the lock.

| Buffer | Type | Capacity | Duration |
|---|---|---|---|
| accelX/Y/Z | float (g) | 5000 | 5 s |
| aeRaw | uint16 counts | 10000 | 2 s |
| currentDecimated | float avg counts | 2000 | 2 s |
| micSamples | int16 | 16000 | 1 s |

### 5.2 MPU6050 driver (built for a noisy I2C bus)

- Full device reset on init; gyro-X PLL clock (the internal 8 MHz oscillator runs the sample rate ~10% fast).
- DLPF_CFG=1 (184 Hz accel BW, 1 kHz base), SMPLRT_DIV=0 → 1000 Hz. FIFO carries accel only (6 B/sample).
- Reads chunked at 21 samples (126 B) because Wire's RX buffer is 128 B; each read retried up to 3×.
- FIFO count ≥ 1024 → overflow: reset FIFO, count it (alignment lost).
- **Gravity check:** batch of ≥20 samples whose mean vector magnitude is outside 0.5–1.6 g is treated as misaligned → drop batch, reset FIFO.
- **Self-heal:** re-init after ~300 ms of empty drains, or when `configIntact()` (checked ~1/s) finds registers drifted.
- Counters: `i2cRetries`, `i2cFailures`, `reinits`, `accelMisaligned`, `accelFifoOverflows`.

### 5.3 Microphone

INMP441 sample `>> 14`, clipped to int16 (clips on loud input rather than wrapping). No dB/SPL calibration.

### 5.4 Serial interface (115200)

- Stats block every 5 s: target vs achieved rate per channel, I2C health counters, buffer fill, temperature.
- Commands (+Enter): `s` stats, `a`/`e`/`c`/`m` CSV dumps (accel 500, AE 2000, current 500, mic 2000), `t` temperature.
- Log tags: `[MQTT]`, `[RAW]`, `[FEAT]`, `[CLOUD]`, `[WiFi]`.

## 6. Feature extraction (`a1_features.h`, `feature_task.h`)

Starts 10 s after boot; recomputes every 30 s (matches the telemetry heartbeat).

| Channel | Window | Samples |
|---|---|---|
| Accel (per axis) | 1.5 s @ 1 kHz | 1500 |
| AE | 1.0 s @ 5 kHz | 5000 |
| Current | 1.5 s @ 1 kHz | 1500 |
| Mic | 1.0 s @ 16 kHz | 16000 |

A channel is computed only if its ring holds the full window; otherwise it's marked invalid.

**Numerics are a contract** (header says they match the Python reference on real captures for all six channels; do not tidy without re-running the parity test):

1. Remove mean → 2. Hann over the **original n** (`n-1` denominator) → 3. zero-pad to next power of two → 4. in-place radix-2 float FFT (twiddles in double).

Variance is population (like `np.var`); kurtosis is excess (−3); AE threshold is 95th percentile with linear interpolation (numpy default).

**Features**

- Per accel axis (14): `mean, variance, std, skewness, kurtosis, rms, rss, ss, shape_factor, impulse_factor, crest_factor, band_low_energy, band_mid_energy, band_high_energy`
- AE (5): `cps, threshold_used, band_low, band_mid, band_high` (bands = fractions of total energy)
- Mic (4): `band_low, band_mid, band_high` (fractions), `spectral_centroid_hz`
- Current (2): `rms_raw, mean_raw` — raw ADC counts, **not amps**

Bands = three equal thirds of 0..Nyquist. Accel band energy is raw; AE/mic are normalised.

**Memory:** buffers allocated once in PSRAM. Largest FFT 16384 (mic): FFT buf ~128 KB, magnitude ~32 KB, sort ~64 KB. Result in static `FeatureSet` guarded by `gFeatMutex`.

## 7. Network and messaging

Two independent publishing paths.

### 7.1 Local path: Pi gateway (`MqttTransport`, plain TCP)

- Broker `192.168.8.50:1883`, user/password auth.
- Identity: `SITE_ID="badulla"`, `PUMP_ID="test"`, `NODE_ID="a1"`; client ID `a1_<PUMP_ID>`.
- Persistent session (`cleanSession=false`). LWT on status topic: QoS 1, retained, `{"v":1,"status":"offline"}`. On connect publishes `{"v":1,"status":"online"}` retained.
- Reconnect: ≥3 s between WiFi/MQTT attempts. PubSubClient buffer 4160 B.
- NTP: `pool.ntp.org`, then `time.google.com`; UTC. "Synced" = `time() > 1700000000`. No publishing before sync.
- **`PUMP_ID` gate:** stays `"test"` until Phase 4 yields real calibrated features, so placeholder data doesn't pollute the healthy-baseline training bucket. Current calibration is still missing, so the gate hasn't been lifted.

**Topic tree:** `nwsdb/{site}/{pump_id}/{node}/{telemetry|status|raw}`

**Telemetry** — `.../telemetry`, every 30 s, not retained:

```json
{
  "v": 1, "site": "badulla", "pump_id": "test", "node": "a1",
  "type": "telemetry",
  "ts": "2026-10-06T09:15:02.120Z",
  "seq": 42, "up_s": 1260,
  "data": { "temp_c": 27.31, "accel_x_rms": 0.0, "ae_cps": 250.0 }
}
```

`seq` resets on reboot. `data` = `temp_c` + up to 53 feature keys (e.g. `accel_x_std`, `ae_band_low`, `mic_spectral_centroid_hz`, `current_rms_raw`). Key names match the Python reference (`feature_extraction.py`).

**Failed-sensor rule (gateway contract):** values that can't be computed are **omitted**, never sent as 0. NaN/inf are omitted too.

**Raw capture** — `.../raw`, every 5 min, binary. Waits for MQTT + NTP. One `capture_id` per cycle, shared across channels. Each message is a 21-byte packed little-endian header followed by samples (Pi parses with `struct.unpack('<IIBHHII', ...)`):

```
uint32 capture_id | uint32 capture_unix_s | uint8 channel_id |
uint16 chunk_index | uint16 chunk_count | uint32 sample_rate_hz | uint32 sample_count
```

| ID | Channel | Sample type |
|---|---|---|
| 0 | accel X | float32 (g) |
| 1 | accel Y | float32 (g) |
| 2 | accel Z | float32 (g) |
| 3 | AE | uint16 raw counts |
| 4 | current | float32 averaged counts |
| 5 | mic | int16 |

Max 4096 B per message (header + data), 20 ms between chunks; a failed chunk is lost. Capture windows equal the feature windows (accel 1.5 s, AE 1.0 s, current 1.5 s, mic 1.0 s).

### 7.2 Cloud diagnostics path (`cloud_diag.h`)

- Own `WiFiClientSecure`, own `PubSubClient`, own task. Reads shared state only; reuses WiFi and NTP owned by the local path.
- Broker `cadenceguard.duckdns.org:8883`, TLS validated against ISRG Root X1 (no `setInsecure()`); user `esp32`, password from `secrets_cloud.h`.
- Client ID `a1-esp32-<efuse MAC>`. LWT: retained QoS 1 `"offline"` on `nwsdb/badulla/pump1/a1/status`; publishes retained `"online"` on connect. Retry backoff 5 s doubling to 60 s; TLS timeout 5 s.
- Diag topic `nwsdb/badulla/pump1/a1/diag`, 1 Hz, not retained:

```json
{"ts":1791234567,"accel":0.012,"mic":null,"ae":250.0,"cur":null,"temp":27.3,"rssi":-58,"heap":152344,"up":1260}
```

  - `accel` = √(std_x² + std_y² + std_z²) in g (mean-removed, excludes gravity).
  - `mic` always `null` (no dB level computed). `cur` `null` (no amps calibration; `CLOUD_DIAG_CUR_RAW_COUNTS=1` publishes raw counts instead).
  - `ts` is integer Unix seconds.

## 8. Conventions that look like deliberate standards

1. Never publish 0 for a failed sensor — omit the key or use null.
2. Names carry units and calibration state (`current_rms_raw`, deliberately not `current_rms_a`).
3. Envelope: `v, site, pump_id, node, type, ts, seq, up_s, data`.
4. Timestamps: ISO-8601 UTC with ms on the Pi path, from NTP; don't publish before sync.
5. Topic tree `nwsdb/<site>/<pump>/<node>/<kind>`.
6. Status is retained + LWT + QoS 1.
7. 30 s telemetry cadence (intended for A1/A2 alignment).
8. Feature names match the Python reference; a C/Python parity test gates numeric changes.
9. Raw frame format and channel-ID registry are a shared contract with the Pi parser.
10. Producers never block: drop and count.
11. Measure achieved rates; lower targets rather than accept silently wrong rates.
12. Secrets live in gitignored headers with a committed `.example`.
13. Large buffers go to PSRAM with an internal-RAM fallback.
14. Comments record *why* for non-obvious choices.

## 9. Issues found

1. **`ae_cps` is ~constant by construction.** Threshold = 95th percentile of the same window, so ~5% of samples always exceed it (~250 counts/s at 5 kHz). Marked placeholder in code; needs a fixed/baseline threshold.
2. **Shared MQTT client used from two tasks.** `captureTask` calls `publishRaw` on the same `PubSubClient` that `mqttTask` runs `loop()`/`publish()` on. PubSubClient isn't thread-safe and mqtt (prio 3) can preempt capture (prio 2) mid-publish.
3. **AE is band-limited to 2.5 kHz** by the 5 kHz sampling; real AE is typically far higher, so it's closer to a high-frequency vibration channel.
4. **Accel bands vs DLPF:** bands span 0–500 Hz but the DLPF cuts at 184 Hz, so the "high" band (>333 Hz) is mostly noise.
5. **`pump1` hardcoded in cloud topics** vs `PUMP_ID="test"` on the Pi path. Status payload formats also differ (JSON vs plain strings).
6. **Telemetry can carry features up to 30 s old** (feature and heartbeat timers aren't synchronised).
7. **NTP is started only in `mqttTask`;** the cloud path depends on it.
8. **Mic window = mic ring capacity** (16000), zero slack. Feature/capture windows are tied only by convention.
9. **Stale comments:** `config.h` and the README disagree on rates/decimation.
10. **Repo state:** one commit, parent dirs untracked, root `README.md` empty, `img/cadenceguard-gw-clean-2026-10-06.img` (7 MB, presumably a Pi gateway image) undocumented.

## 10. A2 standard: copy vs decide

**Copy as-is:** §7–8 (envelope, topic tree, status/LWT, failed-sensor rule, naming, NTP gating, secrets pattern), the task/core split, ring buffer, PSRAM allocation helper, stats + serial-command pattern, header-per-concern layout.

**Parameterise for A2:**
- `NODE_ID "a2"`, `MQTT_CLIENT_ID`, topics.
- Channel-ID registry: continue from 6 or namespace per node (the `node` topic segment already disambiguates).
- Feature key prefixes per sensor (`<sensor>_<axis?>_<stat>`).
- Own `FEATURE_*` windows, with a parity test against a Python reference before shipping.

**Open decisions (A2's hardware/spec isn't in this repo):**
- A2's sensor set, and whether the 30 s heartbeat and `seq` semantics are shared.
- Extract a shared `common/` library (ring buffer, transport, NTP, envelope builder, raw framing) now, or accept drift from copying.
- Fix the §9 issues in A1 first (shared-client race and `pump1` hardcoding first) so A2 doesn't inherit them.
- Whether cloud diagnostics is per-node or A1-only.
