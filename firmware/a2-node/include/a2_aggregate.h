#pragma once
// Pure logic: 1 Hz readings -> 30 s window result. NO Arduino dependency,
// so it compiles and is unit-tested on a PC (test/test_aggregate).

#include <stdint.h>
#include <math.h>
#include "calibration.h"

namespace a2 {

constexpr uint32_t WINDOW_S         = 30;     // telemetry window
constexpr uint32_t SAMPLE_PERIOD_MS = 1000;   // one reading per second
constexpr uint32_t MIN_VALID_PCT    = 60;     // window needs >= 60% valid readings

// Per-reading validity (electrical plausibility only, NOT accuracy).
constexpr int      ADC_RAW_MIN_EXCL = 5;      // raw must be > 5
constexpr int      ADC_RAW_MAX_EXCL = 4090;   // raw must be < 4090
constexpr uint32_t MV_MAX           = 3300;   // 0 < mV <= 3300

inline bool isReadingValid(int raw, uint32_t mv) {
    return raw > ADC_RAW_MIN_EXCL && raw < ADC_RAW_MAX_EXCL
        && mv > 0 && mv <= MV_MAX;
}

// True if `part` of `total` readings meets MIN_VALID_PCT (integer maths).
inline bool meetsValidFraction(uint32_t part, uint32_t total) {
    return total > 0 && (uint64_t)part * 100 >= (uint64_t)total * MIN_VALID_PCT;
}

struct SensorResult {
    bool     valid;    // window-level: enough valid readings
    uint32_t n;        // valid readings that went into the means
    double   rawMean;  // meaningful only if valid
    double   mvMean;   // meaningful only if valid
};

struct WindowResult {
    uint32_t     samples;      // readings taken in the window
    SensorResult ph, turbidity, tds;
    uint32_t     flowPulses;   // summed over the window
    bool         flowValid;    // enough readings were taken to trust the sum
};

class WindowAccumulator {
public:
    WindowAccumulator() { reset(); }

    void reset() {
        _samples = 0;
        _flowPulses = 0;
        for (int i = 0; i < 3; i++) { _sumRaw[i] = 0; _sumMv[i] = 0; _nValid[i] = 0; }
    }

    uint32_t samples() const { return _samples; }

    // sensor order: 0 = ph, 1 = turbidity, 2 = tds
    void addSample(const int raw[3], const uint32_t mv[3], uint32_t flowPulses) {
        _samples++;
        _flowPulses += flowPulses;
        for (int i = 0; i < 3; i++) {
            if (isReadingValid(raw[i], mv[i])) {
                _sumRaw[i] += raw[i];
                _sumMv[i]  += mv[i];
                _nValid[i]++;
            }
        }
    }

    // `expected` = readings a full window should hold (WINDOW_S).
    WindowResult finalize(uint32_t expected = WINDOW_S) const {
        WindowResult r;
        r.samples = _samples;
        SensorResult* out[3] = { &r.ph, &r.turbidity, &r.tds };
        for (int i = 0; i < 3; i++) {
            SensorResult& s = *out[i];
            s.n = _nValid[i];
            s.valid = meetsValidFraction(_nValid[i], _samples);
            s.rawMean = s.valid ? _sumRaw[i] / _nValid[i] : 0;
            s.mvMean  = s.valid ? _sumMv[i]  / _nValid[i] : 0;
        }
        r.flowPulses = _flowPulses;
        r.flowValid  = meetsValidFraction(_samples, expected);
        return r;
    }

private:
    uint32_t _samples, _flowPulses;
    double   _sumRaw[3], _sumMv[3];
    uint32_t _nValid[3];
};

// ---- Calibration (all disabled until a2_calibration.h says otherwise) ----

struct CalConfig {
    bool             enabled;
    CalibrationCurve ph, turbidity, tds;
    double           flowKPulsesPerLitre;   // 0 = not calibrated
};

// *_calibrated = the sensor HAS a calibration. *value is meaningful only if
// the matching *_has is true (calibrated AND window valid).
struct CalibratedWindow {
    bool   phCalibrated, turbidityCalibrated, tdsCalibrated, flowCalibrated;
    bool   phHas, turbidityHas, tdsHas, flowHas;
    double ph, turbidityNtu, tdsPpm, flowLpm;
};

inline CalibratedWindow calibrate(const WindowResult& w, const CalConfig& c,
                                  uint32_t windowS = WINDOW_S) {
    CalibratedWindow o = {};
    if (!c.enabled) return o;

    o.phCalibrated        = c.ph.configured;
    o.turbidityCalibrated = c.turbidity.configured;
    o.tdsCalibrated       = c.tds.configured;
    o.flowCalibrated      = c.flowKPulsesPerLitre > 0;

    float v;
    if (o.phCalibrated && w.ph.valid &&
        applyCalibration((float)w.ph.mvMean, c.ph, v) && isfinite(v)) {
        o.phHas = true; o.ph = v;
    }
    if (o.turbidityCalibrated && w.turbidity.valid &&
        applyCalibration((float)w.turbidity.mvMean, c.turbidity, v) && isfinite(v)) {
        o.turbidityHas = true; o.turbidityNtu = v;
    }
    if (o.tdsCalibrated && w.tds.valid &&
        applyCalibration((float)w.tds.mvMean, c.tds, v) && isfinite(v)) {
        o.tdsHas = true; o.tdsPpm = v;
    }
    // 0 L/min is a real measurement (flow measured, no pulses); it is only
    // reported when the window was measured. Otherwise flow_lpm is omitted.
    if (o.flowCalibrated && w.flowValid && windowS > 0) {
        o.flowHas = true;
        o.flowLpm = ((double)w.flowPulses / c.flowKPulsesPerLitre) / ((double)windowS / 60.0);
    }
    return o;
}

}  // namespace a2
