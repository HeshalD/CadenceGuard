
#pragma once

// No Arduino dependency, so the PC unit tests can reuse applyCalibration().

// Stores calibration points for one sensor.
// input = measured voltage in mV
// output = known reference value in the sensor's unit.

struct CalibrationCurve {
    float input1;
    float output1;
    float input2;
    float output2;
    bool configured;
};

// Converts a measured input using two reference points.
// Returns false if calibration is not configured.
bool applyCalibration(
    float input,
    const CalibrationCurve& curve,
    float& output
);
