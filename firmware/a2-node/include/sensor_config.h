#pragma once
// ESP32-S3 sensor pin configuration

constexpr int PH_PIN = 1;
constexpr int TURBIDITY_PIN = 2;
constexpr int TDS_PIN = 7;
constexpr int FLOW_PIN = 4;

// Turbidity signal goes through a divider: 10k in series, then 2x10k in parallel (= 5k) to GND.
// Pin sees 5/(10+5) of the sensor voltage, so sensor mV = pin mV * 3.
// Confirmed with a multimeter: sensor out 3.12 V vs GPIO2 node 1.02 V (ratio ~3.06).
constexpr float TURBIDITY_DIVIDER_FACTOR = (10000.0f + 5000.0f) / 5000.0f;

// pH signal uses the same divider (10k series, 2x10k parallel to GND): sensor mV = pin mV * 3.
constexpr float PH_DIVIDER_FACTOR = (10000.0f + 5000.0f) / 5000.0f;

// Sensor acquisition settings
constexpr int ADC_RESOLUTION_BITS = 12;
constexpr int ADC_MAX_COUNT = 4095;
constexpr int ADC_SAMPLE_COUNT = 10;