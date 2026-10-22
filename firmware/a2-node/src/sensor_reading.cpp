
#include <Arduino.h>
#include "sensor_config.h"
#include "sensor_reading.h"

// Flow sensor pulse counter. Shared between the ISR and the sampling task,
// so every access goes through flowMux (dual-core safe, unlike noInterrupts()).
static volatile uint32_t flowPulseCount = 0;
static portMUX_TYPE flowMux = portMUX_INITIALIZER_UNLOCKED;

// Called automatically when a flow pulse is detected
void IRAM_ATTR onFlowPulse() {
    portENTER_CRITICAL_ISR(&flowMux);
    flowPulseCount = flowPulseCount + 1;
    portEXIT_CRITICAL_ISR(&flowMux);
}

// Read and average multiple ADC samples
int readAnalogAverage(int pin) {
    uint32_t total = 0;

    for (int i = 0; i < ADC_SAMPLE_COUNT; i++) {
        total += analogRead(pin);
        delay(2);
    }

    return total / ADC_SAMPLE_COUNT;
}

// Initialise the sensor interfaces
void beginSensorReading() {
    analogReadResolution(ADC_RESOLUTION_BITS);

    // Same ADC setup as diag/wiring_check.cpp (known to read correctly on this board).
    analogSetAttenuation(ADC_11db);
    pinMode(PH_PIN, ANALOG);
    pinMode(TURBIDITY_PIN, ANALOG);
    pinMode(TDS_PIN, ANALOG);

    // Suitable for an open-collector output pulled up to 3.3 V.
    // Confirm the YF-S201 output circuit before using this setting.
    pinMode(FLOW_PIN, INPUT_PULLUP);

    attachInterrupt(
        digitalPinToInterrupt(FLOW_PIN),
        onFlowPulse,
        FALLING
    );
}

// Average the raw count AND the millivolt reading over the same
// ADC_SAMPLE_COUNT samples, so raw and mV describe the same signal.
// (Previously mV was a single sample taken after the raw average.)
static void readAnalogAverageWithMv(int pin, int& raw, uint32_t& millivolts) {
    uint32_t rawTotal = 0;
    uint32_t mvTotal = 0;

    for (int i = 0; i < ADC_SAMPLE_COUNT; i++) {
        rawTotal += analogRead(pin);
        mvTotal += analogReadMilliVolts(pin);
        delay(2);
    }

    raw = rawTotal / ADC_SAMPLE_COUNT;
    millivolts = mvTotal / ADC_SAMPLE_COUNT;
}

// Collect raw sensor measurements
RawSensorReadings readWaterSensors() {
    RawSensorReadings readings;

    readAnalogAverageWithMv(PH_PIN, readings.phRaw, readings.phMillivolts);
    // Undo the divider so phMillivolts is the sensor's real output voltage.
    readings.phMillivolts =
        (uint32_t)(readings.phMillivolts * PH_DIVIDER_FACTOR + 0.5f);
    readAnalogAverageWithMv(TURBIDITY_PIN, readings.turbidityRaw,
                            readings.turbidityMillivolts);
    // Undo the divider so turbidityMillivolts is the sensor's real output voltage.
    readings.turbidityMillivolts =
        (uint32_t)(readings.turbidityMillivolts * TURBIDITY_DIVIDER_FACTOR + 0.5f);
    readAnalogAverageWithMv(TDS_PIN, readings.tdsRaw, readings.tdsMillivolts);

    return readings;
}

// Retrieve pulses counted since the previous call
uint32_t takeFlowPulseCount() {
    portENTER_CRITICAL(&flowMux);
    uint32_t count = flowPulseCount;
    flowPulseCount = 0;
    portEXIT_CRITICAL(&flowMux);

    return count;
}
