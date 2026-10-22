#pragma once
// Calibration for the A2 telemetry. DISABLED: one flag controls everything.
// While it is false, no calibrated number (ph, turbidity_ntu, tds_ppm,
// flow_lpm) is ever reported; only raw counts / millivolts / pulses.
//
// Turn on ONLY after real reference measurements exist: fill in the curves
// below (mV -> unit) and FLOW_K_PULSES_PER_LITRE, then set the flag.

#include "a2_aggregate.h"

#define A2_CALIBRATION_ENABLED false

// input = measured mV, output = reference value; `configured` stays false
// until real points are entered.
constexpr CalibrationCurve PH_CAL        = { 0.0f, 0.0f, 0.0f, 0.0f, false };
constexpr CalibrationCurve TURBIDITY_CAL = { 0.0f, 0.0f, 0.0f, 0.0f, false };
constexpr CalibrationCurve TDS_CAL       = { 0.0f, 0.0f, 0.0f, 0.0f, false };

// Flow K-factor, pulses per litre. 0 = not calibrated, so flow_lpm is omitted.
constexpr double FLOW_K_PULSES_PER_LITRE = 0.0;

inline a2::CalConfig a2CalConfig() {
    return { A2_CALIBRATION_ENABLED, PH_CAL, TURBIDITY_CAL, TDS_CAL,
             FLOW_K_PULSES_PER_LITRE };
}

// Curve as seen by Serial output: never "configured" while calibration is off.
inline CalibrationCurve a2Active(CalibrationCurve c) {
    if (!A2_CALIBRATION_ENABLED) c.configured = false;
    return c;
}
