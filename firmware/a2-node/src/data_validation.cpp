
#include "data_validation.h"
#include "a2_aggregate.h"

// Basic electrical and measurement consistency checks.
// These are NOT sensor calibration or accuracy checks.

bool measurementLooksValid(int raw, uint32_t millivolts) {
    // Single source of truth for the thresholds (also used for the
    // 30 s telemetry windows): raw in (5, 4090), 0 < mV <= 3300.
    return a2::isReadingValid(raw, millivolts);
}

ValidationResult validateReadings(
    const RawSensorReadings& readings
) {
    ValidationResult result;

    result.phValid = measurementLooksValid(
        readings.phRaw,
        readings.phMillivolts
    );

    result.turbidityValid = measurementLooksValid(
        readings.turbidityRaw,
        readings.turbidityMillivolts
    );

    result.tdsValid = measurementLooksValid(
        readings.tdsRaw,
        readings.tdsMillivolts
    );

    return result;
}
