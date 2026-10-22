#pragma once

#include <Arduino.h>

struct RawSensorReadings {
    int phRaw;
    uint32_t phMillivolts;

    int turbidityRaw;
    uint32_t turbidityMillivolts;

    int tdsRaw;
    uint32_t tdsMillivolts;
};

void beginSensorReading();

RawSensorReadings readWaterSensors();

uint32_t takeFlowPulseCount();