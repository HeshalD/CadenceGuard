#pragma once
// Pure logic: WindowResult -> flat telemetry JSON. No Arduino dependency
// (ArduinoJson only), so it is unit-tested on a PC.
//
// Backend rules (Telegraf json_v2 -> InfluxDB):
//  - "data" is FLAT: no nested objects or arrays.
//  - A failed or uncalibrated value is OMITTED: never null, never 0.
//  - Numbers are numbers, flags are JSON booleans, and a key never changes
//    type between messages (counts are ints, measurements are floats).

#include <ArduinoJson.h>
#include <stddef.h>
#include <stdint.h>
#include <math.h>
#include "a2_aggregate.h"

namespace a2 {

struct Envelope {
    const char* site;
    const char* pumpId;
    const char* node;
    const char* ts;      // ISO-8601 UTC with ms, e.g. 2026-10-18T15:30:30.000Z
    uint32_t    seq;
    uint32_t    upS;
};

// Round to `dp` decimals so the JSON stays short and stable.
inline double roundTo(double v, int dp) {
    double m = 1.0;
    for (int i = 0; i < dp; i++) m *= 10.0;
    return round(v * m) / m;
}

namespace detail {
inline void putSensor(JsonObject d, const char* name, const SensorResult& s,
                      bool calibrated, bool hasValue, double value,
                      const char* valueKey) {
    char k[40];
    if (s.valid && isfinite(s.rawMean) && isfinite(s.mvMean)) {
        snprintf(k, sizeof k, "%s_raw", name); d[k] = roundTo(s.rawMean, 1);
        snprintf(k, sizeof k, "%s_mv", name);  d[k] = roundTo(s.mvMean, 1);
    }
    snprintf(k, sizeof k, "%s_n", name);          d[k] = s.n;
    snprintf(k, sizeof k, "%s_valid", name);      d[k] = s.valid;
    snprintf(k, sizeof k, "%s_calibrated", name); d[k] = calibrated;
    if (hasValue && isfinite(value)) d[valueKey] = roundTo(value, 3);
}
}  // namespace detail

// Writes the JSON into out (NUL-terminated). Returns its length, or 0 if it
// would not fit in cap (the caller must then drop the message).
inline size_t buildTelemetryJson(char* out, size_t cap, const Envelope& e,
                                 const WindowResult& w, const CalibratedWindow& c,
                                 uint32_t windowS = WINDOW_S) {
    JsonDocument doc;
    doc["v"] = 1;
    doc["site"] = e.site;
    doc["pump_id"] = e.pumpId;
    doc["node"] = e.node;
    doc["type"] = "telemetry";
    doc["ts"] = e.ts;
    doc["seq"] = e.seq;
    doc["up_s"] = e.upS;

    JsonObject d = doc["data"].to<JsonObject>();
    d["window_s"] = windowS;
    d["samples"]  = w.samples;

    detail::putSensor(d, "ph",        w.ph,        c.phCalibrated,        c.phHas,        c.ph,           "ph");
    detail::putSensor(d, "turbidity", w.turbidity, c.turbidityCalibrated, c.turbidityHas, c.turbidityNtu, "turbidity_ntu");
    detail::putSensor(d, "tds",       w.tds,       c.tdsCalibrated,       c.tdsHas,       c.tdsPpm,       "tds_ppm");

    d["flow_pulses"]    = w.flowPulses;
    d["flow_valid"]     = w.flowValid;
    d["flow_calibrated"] = c.flowCalibrated;
    if (c.flowHas && isfinite(c.flowLpm)) d["flow_lpm"] = roundTo(c.flowLpm, 3);

    if (cap == 0 || measureJson(doc) + 1 > cap) return 0;
    return serializeJson(doc, out, cap);
}

}  // namespace a2
