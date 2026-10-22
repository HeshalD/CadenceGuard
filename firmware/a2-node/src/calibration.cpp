
#include "calibration.h"

bool applyCalibration(
    float input,
    const CalibrationCurve& curve,
    float& output
) {
    // Do not calculate a result without real calibration data.
    if (!curve.configured) {
        return false;
    }

    // Prevent division by zero.
    if (curve.input1 == curve.input2) {
        return false;
    }

    // Two-point linear interpolation.
    float slope =
        (curve.output2 - curve.output1) /
        (curve.input2 - curve.input1);

    output =
        curve.output1 +
        slope * (input - curve.input1);

    return true;
}
