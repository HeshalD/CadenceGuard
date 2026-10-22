#include <Arduino.h>

#include "sensor_config.h"
#include "sensor_reading.h"
#include "data_validation.h"
#include "timestamp.h"
#include "calibration.h"
#include "a2_calibration.h"   // calibration stays disabled behind one flag
#include "a2_aggregate.h"
#include "a2_telemetry.h"
#include "cloud_publisher.h"   // separate TLS diagnostics task (cloud)

// Per-second Serial dump of every reading (the original bring-up output).
// Build with -D PRINT_EACH_READING=0 to silence it.
#ifndef PRINT_EACH_READING
#define PRINT_EACH_READING 1
#endif

static a2::WindowAccumulator window;
static uint32_t nextSampleMs = 0;
static uint32_t lastPulseTakeMs = 0;   // for the actual flow sample period

void setup() {
    Serial.begin(115200);
    delay(1000);

    Serial.println();
    Serial.println("================================");
    Serial.println("A2 Water Quality Sensor Node");
    Serial.println("ESP32-S3 / PlatformIO");
    Serial.println("WiFi + NTP + MQTT telemetry");
    Serial.println("================================");
    Serial.printf("Calibration: %s\n", A2_CALIBRATION_ENABLED ? "ENABLED" : "DISABLED");
    Serial.printf("Topic: %s\n", TOPIC_TELEMETRY);

    beginSensorReading();
    Serial.println("Sensor interfaces initialised.");

    // ADC sanity check BEFORE WiFi/MQTT starts: if these are non-zero but the loop later
    // prints zeros, the network start-up is interfering with the ADC.
    Serial.printf("ADC pre-network check: pH=%d Turb=%d TDS=%d (raw)\n",
                  analogRead(PH_PIN), analogRead(TURBIDITY_PIN), analogRead(TDS_PIN));

    telemetryBegin();   // spawns the MQTT task (owns WiFi + local broker)
    cloudPublisherBegin();   // spawns the cloud diagnostics task (own TLS client)
    nextSampleMs = millis() + a2::SAMPLE_PERIOD_MS;
}

#if PRINT_EACH_READING
void printCalibratedValue(
    const char* name,
    float inputMillivolts,
    const CalibrationCurve& curve,
    const char* unit
) {
    float calibratedValue = 0.0f;

    bool calibrated = applyCalibration(
        inputMillivolts,
        curve,
        calibratedValue
    );

    if (calibrated) {
        Serial.printf(
            "%s: %.2f %s\n",
            name,
            calibratedValue,
            unit
        );
    } else {
        Serial.printf(
            "%s: NOT CALIBRATED\n",
            name
        );
    }
}

void printReading(const RawSensorReadings& data, const ValidationResult& validation, uint32_t pulses) {
    Serial.println();
    Serial.println("--- A2 Sensor Data ---");

    Serial.printf(
        "Timestamp: %lu ms\n",
        (unsigned long)getTimestampMs()
    );

    Serial.printf(
        "pH raw=%d, voltage=%lu mV, valid=%s\n",
        data.phRaw,
        (unsigned long)data.phMillivolts,
        validation.phValid ? "YES" : "NO"
    );

    Serial.printf(
        "Turbidity raw=%d, voltage=%lu mV, valid=%s\n",
        data.turbidityRaw,
        (unsigned long)data.turbidityMillivolts,
        validation.turbidityValid ? "YES" : "NO"
    );

    Serial.printf(
        "TDS raw=%d, voltage=%lu mV, valid=%s\n",
        data.tdsRaw,
        (unsigned long)data.tdsMillivolts,
        validation.tdsValid ? "YES" : "NO"
    );

    Serial.printf(
        "Flow: %lu pulses per reporting interval\n",
        (unsigned long)pulses
    );

    Serial.println("--- Calibrated Values ---");

    printCalibratedValue("pH", data.phMillivolts, a2Active(PH_CAL), "pH");
    printCalibratedValue("Turbidity", data.turbidityMillivolts, a2Active(TURBIDITY_CAL), "NTU");
    printCalibratedValue("TDS", data.tdsMillivolts, a2Active(TDS_CAL), "ppm");
}
#endif

void loop() {
    // Absolute schedule: no drift, and never blocked by the network
    // (all network calls live in the MQTT task).
    uint32_t now = millis();
    if ((int32_t)(now - nextSampleMs) < 0) {
        delay(1);
        return;
    }
    nextSampleMs += a2::SAMPLE_PERIOD_MS;
    if ((int32_t)(now - nextSampleMs) >= 0) {
        nextSampleMs = now + a2::SAMPLE_PERIOD_MS;   // fell far behind: resync
    }

    // Step 1: acquire (10-sample ADC averages) and read-and-clear the flow count
    RawSensorReadings data = readWaterSensors();
    uint32_t pulses = takeFlowPulseCount();
    uint32_t takeMs = millis();
    // Flow in pulses/s = pulses / actual time since the previous take (no K-factor).
    // The first sample has no previous take, so it is reported as null.
    float flowPps = NAN;
    if (lastPulseTakeMs != 0 && takeMs != lastPulseTakeMs) {
        flowPps = pulses * 1000.0f / (float)(takeMs - lastPulseTakeMs);
    }
    lastPulseTakeMs = takeMs;
    // Latest values for the cloud task: non-blocking, never touched by the flow ISR.
    cloudSharedUpdate((float)data.turbidityMillivolts, (float)data.tdsMillivolts,
                      (float)data.phMillivolts, flowPps);

    // Step 2: per-reading validity (Serial only; the window re-checks per reading)
#if PRINT_EACH_READING
    ValidationResult validation = validateReadings(data);
    printReading(data, validation, pulses);
#endif

    // Step 3: accumulate; every WINDOW_S readings, hand the result to the network task
    const int      raw[3] = { data.phRaw, data.turbidityRaw, data.tdsRaw };
    const uint32_t mv[3]  = { data.phMillivolts, data.turbidityMillivolts, data.tdsMillivolts };
    window.addSample(raw, mv, pulses);

    if (window.samples() >= a2::WINDOW_S) {
        telemetryPublishWindow(window.finalize());
        window.reset();
    }
}
