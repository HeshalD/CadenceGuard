// CadenceGuard Component A1 — Phase 1: Acquisition Engine
//
// What this does: samples all five channels continuously, each at its
// own fixed rate, into PSRAM ring buffers. Nothing is analysed here —
// that's Phase 4. This firmware's only job is to prove the sampling is
// steady and complete, and to let you pull data off over serial to look
// at on a laptop.
//
// Serial commands (type the letter + Enter in the Serial Monitor):
//   s  -> print rate-verification stats for all channels
//   a  -> dump last 500 accel samples as CSV (g units)
//   e  -> dump last 2000 AE raw samples as CSV
//   c  -> dump last 500 current (decimated) samples as CSV
//   m  -> dump last 2000 mic samples as CSV
//   t  -> print last temperature reading
//
// IMPORTANT — things you need to verify, not assume correct:
//   1. AE_TARGET_SAMPLE_RATE_HZ in config.h is a first guess. Check the
//      'achieved' rate the monitor task prints. If it's far below target,
//      lower the target and retest — don't just accept a silently wrong rate.
//   2. This uses adc_oneshot + a periodic timer, not the ESP32's DMA-based
//      continuous ADC. It's simpler and more portable across core versions,
//      but if you can't hit the AE rate you want, continuous ADC is the
//      next thing to try — flag it to me if you hit that wall.

#include <Arduino.h>
#include <Wire.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <ArduinoJson.h>
#include "driver/i2s.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_timer.h"

#include "config.h"
#include "ring_buffer.h"
#include "mpu6050_fifo.h"
#include "mqtt_secrets.h"
#include "mqtt_config.h"
#include "ntp_time.h"
#include "mqtt_transport.h"
#include "raw_capture_config.h"
#include "raw_capture.h"

// ---------------- Shared state ----------------

Mpu6050Fifo mpu;
RingBuffer<float> accelX, accelY, accelZ;     // units: g
RingBuffer<uint16_t> aeRaw;                   // raw 12-bit ADC counts
RingBuffer<float> currentDecimated;           // averaged ADC counts
RingBuffer<int16_t> micSamples;
#include "feature_task.h"
MqttTransport mqttTransport;
OneWire oneWire(PIN_ONEWIRE_TEMP);
DallasTemperature tempSensor(&oneWire);
volatile float lastTempC = NAN;
volatile bool tempSensorFound = false;

// Rate-verification counters (reset every report interval)
volatile uint32_t accelSamplesThisWindow = 0;
volatile uint32_t aeSamplesThisWindow = 0;
volatile uint32_t currentSamplesThisWindow = 0;
volatile uint32_t micSamplesThisWindow = 0;
volatile uint32_t accelFifoOverflows = 0;
volatile uint32_t accelMisaligned = 0;   // batches dropped by the gravity check

// ---------------- ADC (AE + current, timer-driven) ----------------

adc_oneshot_unit_handle_t adcHandle;
static uint32_t currentAccum = 0;
static int currentAccumN = 0;

static void IRAM_ATTR adcTimerCallback(void* arg) {
    int aeVal = 0, curVal = 0;
    adc_oneshot_read(adcHandle, ADC_CHANNEL_0, &aeVal); // GPIO1
    adc_oneshot_read(adcHandle, ADC_CHANNEL_1, &curVal); // GPIO2

    aeRaw.push((uint16_t)aeVal);
    aeSamplesThisWindow++;

    currentAccum += (uint32_t)curVal;
    currentAccumN++;
    if (currentAccumN >= CURRENT_DECIMATION) {
        currentDecimated.push((float)currentAccum / currentAccumN);
        currentSamplesThisWindow++;
        currentAccum = 0;
        currentAccumN = 0;
    }
}

void setupAdc() {
    adc_oneshot_unit_init_cfg_t initCfg = {};
    initCfg.unit_id = ADC_UNIT_1;
    adc_oneshot_new_unit(&initCfg, &adcHandle);

    adc_oneshot_chan_cfg_t chanCfg = {};
    chanCfg.bitwidth = ADC_BITWIDTH_12;
    chanCfg.atten = ADC_ATTEN_DB_12; // ~0-3.3V range on S3; if your core
                                      // only has ADC_ATTEN_DB_11 defined,
                                      // swap this constant — same voltage
                                      // range, just older naming.
    adc_oneshot_config_channel(adcHandle, ADC_CHANNEL_0, &chanCfg); // GPIO1
    adc_oneshot_config_channel(adcHandle, ADC_CHANNEL_1, &chanCfg); // GPIO2

    esp_timer_create_args_t timerArgs = {};
    timerArgs.callback = &adcTimerCallback;
    timerArgs.name = "ae_current_timer";
    esp_timer_handle_t timer;
    esp_timer_create(&timerArgs, &timer);

    uint64_t periodUs = 1000000ULL / AE_TARGET_SAMPLE_RATE_HZ;
    esp_timer_start_periodic(timer, periodUs);
}

// ---------------- Accelerometer task ----------------

void accelTask(void* arg) {
    AccelSample buf[200];
    const TickType_t drainInterval = pdMS_TO_TICKS(50); // drain ~20x/sec

    for (;;) {
        bool overflowed = false;
        size_t n = mpu.drain(buf, 200, overflowed);
        if (overflowed) accelFifoOverflows++;

        // Misalignment check: the batch mean is the gravity vector (vibration
        // averages out), so its magnitude must be ~1 g whatever the mounting.
        // A FIFO shifted off the 6-byte frame boundary decodes to garbage
        // whose mean is nowhere near 1 g — drop the batch and realign.
        if (n >= 20) {
            float mx = 0, my = 0, mz = 0;
            for (size_t i = 0; i < n; i++) { mx += buf[i].x; my += buf[i].y; mz += buf[i].z; }
            float g = sqrtf(mx*mx + my*my + mz*mz) / n / mpu.lsbPerG();
            if (g < 0.5f || g > 1.6f) {
                mpu.realign();
                accelMisaligned++;
                n = 0;
            }
        }

        for (size_t i = 0; i < n; i++) {
            accelX.push(buf[i].x / mpu.lsbPerG());
            accelY.push(buf[i].y / mpu.lsbPerG());
            accelZ.push(buf[i].z / mpu.lsbPerG());
        }
        accelSamplesThisWindow += n;

        // The sensor can lose its configuration after a bus glitch (FIFO
        // disabled, back asleep, rate changed). Detect that and re-init.
        static int emptyDrains = 0, ticksSinceCheck = 0;
        emptyDrains = (n == 0) ? emptyDrains + 1 : 0;
        bool needReinit = emptyDrains >= 6;               // ~300 ms of nothing
        if (++ticksSinceCheck >= 20) {                    // ~1 s
            ticksSinceCheck = 0;
            if (!mpu.configIntact()) needReinit = true;
        }
        if (needReinit) {
            mpu.reinit();
            emptyDrains = 0;
        }

        vTaskDelay(drainInterval);
    }
}

// ---------------- Microphone task ----------------

void setupI2sMic() {
    i2s_config_t cfg = {};
    cfg.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
    cfg.sample_rate = MIC_SAMPLE_RATE_HZ;
    cfg.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
    cfg.channel_format = I2S_CHANNEL_FMT_ONLY_LEFT;
    cfg.communication_format = I2S_COMM_FORMAT_STAND_I2S;
    cfg.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
    cfg.dma_desc_num = 4;
    cfg.dma_frame_num = 256;
    cfg.use_apll = false;

    i2s_pin_config_t pins = {};
    pins.bck_io_num = PIN_I2S_SCK;
    pins.ws_io_num = PIN_I2S_WS;
    pins.data_out_num = I2S_PIN_NO_CHANGE;
    pins.data_in_num = PIN_I2S_SD;

    i2s_driver_install(I2S_PORT, &cfg, 0, NULL);
    i2s_set_pin(I2S_PORT, &pins);
}

void micTask(void* arg) {
    static int32_t rawBuf[256];
    for (;;) {
        size_t bytesRead = 0;
        i2s_read(I2S_PORT, rawBuf, sizeof(rawBuf), &bytesRead, portMAX_DELAY);
        int samples = bytesRead / sizeof(int32_t);
        for (int i = 0; i < samples; i++) {
            int32_t v = rawBuf[i] >> 14; // matches sanity-check scaling
            if (v > INT16_MAX) v = INT16_MAX;   // clip rather than wrap on loud input
            if (v < INT16_MIN) v = INT16_MIN;
            micSamples.push((int16_t)v);
        }
        micSamplesThisWindow += samples;
    }
}

// ---------------- Temperature task (non-blocking) ----------------

void tempTask(void* arg) {
    tempSensor.begin();
    tempSensorFound = tempSensor.getDeviceCount() > 0;
    tempSensor.setWaitForConversion(false);

    for (;;) {
        if (!tempSensorFound) {
            vTaskDelay(pdMS_TO_TICKS(TEMP_READ_INTERVAL_MS));
            tempSensorFound = tempSensor.getDeviceCount() > 0;
            continue;
        }
        tempSensor.requestTemperatures();
        vTaskDelay(pdMS_TO_TICKS(800)); // 12-bit conversion needs ~750ms;
                                          // this delay only blocks THIS
                                          // task, nothing else.
        float t = tempSensor.getTempCByIndex(0);
        if (t != DEVICE_DISCONNECTED_C) lastTempC = t;

        vTaskDelay(pdMS_TO_TICKS(TEMP_READ_INTERVAL_MS));
    }
}

// ---------------- Rate monitor + serial command task ----------------

static int64_t windowStartUs = 0;

void printStats() {
    // Use the real elapsed time: 's' can be typed mid-window.
    int64_t nowUs = esp_timer_get_time();
    float windowSec = (nowUs - windowStartUs) / 1e6f;
    if (windowSec <= 0) windowSec = 1e-6f;
    windowStartUs = nowUs;
    float accelHz = accelSamplesThisWindow / windowSec;
    float aeHz = aeSamplesThisWindow / windowSec;
    float curHz = currentSamplesThisWindow / windowSec;
    float micHz = micSamplesThisWindow / windowSec;

    Serial.println("---- Rate check (target vs achieved) ----");
    Serial.printf("Accel:   target %4d Hz   achieved %6.1f Hz   FIFO overflows: %lu\n",
                  ACCEL_SAMPLE_RATE_HZ, accelHz, (unsigned long)accelFifoOverflows);
    Serial.printf("         I2C read retries: %lu   unrecovered: %lu   sensor re-inits: %lu (cumulative)\n",
                  (unsigned long)mpu.i2cRetries(), (unsigned long)mpu.i2cFailures(),
                  (unsigned long)mpu.reinits());
    Serial.printf("         batches dropped as misaligned: %lu (cumulative)\n",
                  (unsigned long)accelMisaligned);
    Serial.printf("AE:      target %5d Hz  achieved %6.1f Hz\n",
                  AE_TARGET_SAMPLE_RATE_HZ, aeHz);
    Serial.printf("Current: target ~%4d Hz  achieved %6.1f Hz  (decimated x%d)\n",
                  AE_TARGET_SAMPLE_RATE_HZ / CURRENT_DECIMATION, curHz, CURRENT_DECIMATION);
    Serial.printf("Mic:     target %5d Hz  achieved %6.1f Hz\n",
                  MIC_SAMPLE_RATE_HZ, micHz);
    Serial.printf("Temp:    %s   last reading: %.2f C\n",
                  tempSensorFound ? "OK" : "NOT FOUND",
                  lastTempC);
    Serial.println("Buffer fill (samples held):");
    Serial.printf("  accelX=%u aeRaw=%u current=%u mic=%u\n",
                  (unsigned)accelX.count(), (unsigned)aeRaw.count(),
                  (unsigned)currentDecimated.count(), (unsigned)micSamples.count());
    Serial.println();

    accelSamplesThisWindow = 0;
    aeSamplesThisWindow = 0;
    currentSamplesThisWindow = 0;
    micSamplesThisWindow = 0;
}

void dumpAccel() {
    const size_t N = 500;
    static float bx[N], by[N], bz[N];
    size_t n = accelX.popLatest(bx, N);
    accelY.popLatest(by, N);
    accelZ.popLatest(bz, N);
    Serial.println("x_g,y_g,z_g");
    for (size_t i = 0; i < n; i++) Serial.printf("%.4f,%.4f,%.4f\n", bx[i], by[i], bz[i]);
}

void dumpAe() {
    const size_t N = 2000;
    static uint16_t b[N];
    size_t n = aeRaw.popLatest(b, N);
    Serial.println("ae_raw");
    for (size_t i = 0; i < n; i++) Serial.println(b[i]);
}

void dumpCurrent() {
    const size_t N = 500;
    static float b[N];
    size_t n = currentDecimated.popLatest(b, N);
    Serial.println("current_raw_avg");
    for (size_t i = 0; i < n; i++) Serial.printf("%.2f\n", b[i]);
}

void dumpMic() {
    const size_t N = 2000;
    static int16_t b[N];
    size_t n = micSamples.popLatest(b, N);
    Serial.println("mic_s16");
    for (size_t i = 0; i < n; i++) Serial.println(b[i]);
}

void monitorTask(void* arg) {
    TickType_t lastReport = xTaskGetTickCount();
    windowStartUs = esp_timer_get_time();
    for (;;) {
        if (Serial.available()) {
            char c = Serial.read();
            switch (c) {
                case 's': printStats(); break;
                case 'a': dumpAccel(); break;
                case 'e': dumpAe(); break;
                case 'c': dumpCurrent(); break;
                case 'm': dumpMic(); break;
                case 't': Serial.printf("Temp: %.2f C (found=%d)\n", lastTempC, tempSensorFound); break;
                default: break; // ignore newlines etc.
            }
        }
        if (xTaskGetTickCount() - lastReport >= pdMS_TO_TICKS(MONITOR_REPORT_INTERVAL_MS)) {
            printStats();
            lastReport = xTaskGetTickCount();
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

String buildTelemetryPayload(uint32_t seq) {
    JsonDocument doc;
    doc["v"] = 1;
    doc["site"] = SITE_ID;
    doc["pump_id"] = PUMP_ID;
    doc["node"] = NODE_ID;
    doc["type"] = "telemetry";

    char ts[32];
    ntpGetIso8601Utc(ts, sizeof(ts));
    doc["ts"] = ts;
    doc["seq"] = seq;
    doc["up_s"] = millis() / 1000;

    JsonObject data = doc["data"].to<JsonObject>();

    float tempC = lastTempC;
    if (tempSensorFound && !isnan(tempC)) data["temp_c"] = tempC;
    // else: omitted entirely, per the "never 0" rule for a failed sensor
    // (also omitted until the first conversion completes, when it's still NaN)

    featuresToJson(data);

    String out;
    serializeJson(doc, out);
    return out;
}

void mqttTask(void* arg) {
    ntpTimeBegin(NTP_SERVER_1, NTP_SERVER_2);
    mqttTransport.begin(WIFI_SSID, WIFI_PASSWORD, MQTT_BROKER_IP, MQTT_BROKER_PORT,
                         MQTT_CLIENT_ID, MQTT_USERNAME, MQTT_PASSWORD, TOPIC_STATUS);

    uint32_t seq = 0;
    unsigned long lastHeartbeat = 0;

    for (;;) {
        mqttTransport.loop();

        if (millis() - lastHeartbeat > HEARTBEAT_INTERVAL_MS) {
            lastHeartbeat = millis();
            if (!ntpTimeIsSynced()) {
                Serial.println("[MQTT] skipping publish — NTP not synced yet");
            } else {
                String payload = buildTelemetryPayload(seq++);
                bool ok = mqttTransport.publish(TOPIC_TELEMETRY, payload, false);
                Serial.printf("[MQTT] publish %s: %s\n", ok ? "OK" : "FAILED", payload.c_str());
            }
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

// ---------------- Raw capture task ----------------

void captureTask(void* arg) {
    uint32_t captureId = 0;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(CAPTURE_INTERVAL_MS));
        if (!mqttTransport.connected() || !ntpTimeIsSynced()) {
            Serial.println("[RAW] skipping capture — not connected or time not synced");
            continue;
        }
        uint32_t unixS = (uint32_t)time(nullptr);
        captureId++;
        Serial.printf("[RAW] starting capture %u\n", captureId);

        // Accelerometer — 3 channels, popLatest already returns float g
        {
            size_t n = (size_t)(CAPTURE_ACCEL_SECONDS * ACCEL_SAMPLE_RATE_HZ);
            static float bx[4000], by[4000], bz[4000];
            size_t got = accelX.popLatest(bx, n);
            accelY.popLatest(by, n);
            accelZ.popLatest(bz, n);
            publishChannelCapture(mqttTransport, captureId, unixS, CH_ACCEL_X,
                                   ACCEL_SAMPLE_RATE_HZ, (uint8_t*)bx, got, sizeof(float));
            publishChannelCapture(mqttTransport, captureId, unixS, CH_ACCEL_Y,
                                   ACCEL_SAMPLE_RATE_HZ, (uint8_t*)by, got, sizeof(float));
            publishChannelCapture(mqttTransport, captureId, unixS, CH_ACCEL_Z,
                                   ACCEL_SAMPLE_RATE_HZ, (uint8_t*)bz, got, sizeof(float));
        }
        // AE — raw uint16 counts
        {
            size_t n = (size_t)(CAPTURE_AE_SECONDS * AE_TARGET_SAMPLE_RATE_HZ);
            static uint16_t b[8000];
            size_t got = aeRaw.popLatest(b, n);
            publishChannelCapture(mqttTransport, captureId, unixS, CH_AE,
                                   AE_TARGET_SAMPLE_RATE_HZ, (uint8_t*)b, got, sizeof(uint16_t));
        }
        // Current — averaged float counts
        {
            size_t n = (size_t)(CAPTURE_CURRENT_SECONDS * (AE_TARGET_SAMPLE_RATE_HZ / CURRENT_DECIMATION));
            static float b[3000];
            size_t got = currentDecimated.popLatest(b, n);
            publishChannelCapture(mqttTransport, captureId, unixS, CH_CURRENT,
                                   AE_TARGET_SAMPLE_RATE_HZ / CURRENT_DECIMATION,
                                   (uint8_t*)b, got, sizeof(float));
        }
        // Mic — raw int16
        {
            size_t n = (size_t)(CAPTURE_MIC_SECONDS * MIC_SAMPLE_RATE_HZ);
            static int16_t b[16000];
            size_t got = micSamples.popLatest(b, n);
            publishChannelCapture(mqttTransport, captureId, unixS, CH_MIC,
                                   MIC_SAMPLE_RATE_HZ, (uint8_t*)b, got, sizeof(int16_t));
        }
        Serial.printf("[RAW] capture %u done\n", captureId);
    }
}

#include "cloud_diag.h"   // independent live-diagnostics publisher (TLS, cloud broker)

// ---------------- Setup ----------------

void setup() {
    Serial.begin(115200);
    delay(1000);
    Serial.println("=== CadenceGuard A1 — Phase 1 Acquisition Engine ===");

    if (!accelX.begin(ACCEL_RING_CAPACITY) || !accelY.begin(ACCEL_RING_CAPACITY) ||
        !accelZ.begin(ACCEL_RING_CAPACITY) || !aeRaw.begin(AE_RING_CAPACITY) ||
        !currentDecimated.begin(CURRENT_RING_CAPACITY) || !micSamples.begin(MIC_RING_CAPACITY)) {
        Serial.println("FATAL: ring buffer allocation failed (check PSRAM config)");
        while (1) delay(1000);
    }

    // Clock passed to begin() rather than a later setClock(): 400 kHz cuts
    // each FIFO burst's time on the bus by 4x, so fewer noise windows.
    Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL, 400000);
    if (!mpu.begin(MPU6050_ADDR, 2 /* ±8g */)) {
        Serial.printf("WARNING: MPU6050 init reported failure (WHO_AM_I=0x%02X)\n", mpu.lastWhoAmI());
    } else {
        Serial.println("MPU6050 FIFO initialised at 1kHz, +/-8g");
    }

    // Bring-up switches: add -D DISABLE_ADC=1 / -D DISABLE_MIC=1 to
    // build_flags to find out which subsystem disturbs the I2C bus.
#ifndef DISABLE_ADC
    setupAdc();
    Serial.println("ADC timer sampling started (AE + current)");
#endif

#ifndef DISABLE_MIC
    setupI2sMic();
    Serial.println("I2S mic initialised");
#endif

    // Pin acquisition-heavy tasks to core 1, leave core 0 for
    // WiFi/comms in later phases.
    xTaskCreatePinnedToCore(mqttTask, "mqtt", 6144, NULL, 3, NULL, 0);
    xTaskCreatePinnedToCore(accelTask, "accel", 4096, NULL, 5, NULL, 1);
#ifndef DISABLE_MIC
    xTaskCreatePinnedToCore(micTask, "mic", 4096, NULL, 5, NULL, 1);
#endif
    xTaskCreatePinnedToCore(tempTask, "temp", 2048, NULL, 1, NULL, 0);
    xTaskCreatePinnedToCore(monitorTask, "monitor", 4096, NULL, 2, NULL, 0);
    xTaskCreatePinnedToCore(captureTask, "capture", 6144, NULL, 2, NULL, 0);
    xTaskCreatePinnedToCore(featureTask, "feature", 6144, NULL, 1, NULL, 0);
    // Cloud diagnostics: low priority, core 0 (comms core; accel/mic own core 1).
    xTaskCreatePinnedToCore(cloudDiagTask, "cloud_diag", 10240, NULL, 1, NULL, 0);

    Serial.println("=== All tasks started. Type 's' + Enter for stats. ===\n");
}

void loop() {
    vTaskDelete(NULL); // everything happens in FreeRTOS tasks
}
