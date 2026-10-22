#pragma once

#include "sensor_reading.h"

struct ValidationResult {
    bool phValid;
    bool turbidityValid;
    bool tdsValid;
};

ValidationResult validateReadings(
    const RawSensorReadings& readings
);
