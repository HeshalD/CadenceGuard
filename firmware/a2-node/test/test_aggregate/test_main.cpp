// Native (PC) tests for the pure logic: a2_aggregate.h + a2_payload.h.
// Run: pio test -e native
#include <unity.h>
#include <string>
#include <cstring>
#include <cstdio>

#include "a2_payload.h"
#include "mqtt_config.h"   // macros only
#include "../../src/calibration.cpp"   // pure two-point maths, reused as-is

using namespace a2;

void setUp() {}
void tearDown() {}

// ---------- helpers ----------
struct R { int raw; uint32_t mv; };
static const R GOOD_PH   = { 2048, 1650 };
static const R GOOD_TURB = { 1500, 1209 };
static const R GOOD_TDS  = { 900,  725 };
static const R BAD       = { 0, 0 };        // failed reading

static WindowResult makeWindow(int n, int nBadPh, int nBadTurb, int nBadTds,
                               uint32_t pulsesPerSample = 0) {
    WindowAccumulator acc;
    for (int i = 0; i < n; i++) {
        R ph = i < nBadPh ? BAD : GOOD_PH;
        R tu = i < nBadTurb ? BAD : GOOD_TURB;
        R td = i < nBadTds ? BAD : GOOD_TDS;
        int raw[3] = { ph.raw, tu.raw, td.raw };
        uint32_t mv[3] = { ph.mv, tu.mv, td.mv };
        acc.addSample(raw, mv, pulsesPerSample);
    }
    return acc.finalize();
}

static CalConfig uncalibrated() {
    CalConfig c = {};
    return c;   // enabled=false
}

static CalConfig fullyCalibrated() {
    CalConfig c = {};
    c.enabled = true;
    c.ph        = { 1000.0f, 4.0f, 2000.0f, 10.0f, true };   // 6 pH / V
    c.turbidity = { 500.0f, 0.0f, 2500.0f, 1000.0f, true };
    c.tds       = { 0.0f, 0.0f, 1000.0f, 500.0f, true };
    c.flowKPulsesPerLitre = 450.0;
    return c;
}

static std::string build(const WindowResult& w, const CalConfig& cc, uint32_t seq = 42) {
    static char buf[MQTT_BUFFER_SIZE];
    Envelope e = { SITE_ID, PUMP_ID, NODE_ID, "2026-10-18T15:30:30.000Z", seq, 1260 };
    size_t n = buildTelemetryJson(buf, sizeof buf, e, w, calibrate(w, cc));
    TEST_ASSERT_GREATER_THAN(0, n);
    TEST_ASSERT_EQUAL(strlen(buf), n);
    return std::string(buf, n);
}

static JsonDocument parse(const std::string& s) {
    JsonDocument d;
    DeserializationError err = deserializeJson(d, s);
    TEST_ASSERT_FALSE_MESSAGE(err, err.c_str());
    return d;
}

// Raw text of a value in the "data" object, e.g. "2048.4" or "true".
static std::string rawText(const std::string& json, const char* key) {
    std::string k = std::string("\"") + key + "\":";
    size_t p = json.find(k);
    if (p == std::string::npos) return "";
    p += k.size();
    size_t q = json.find_first_of(",}", p);
    return json.substr(p, q - p);
}

// ---------- tests ----------
void test_reading_validity_boundaries() {
    TEST_ASSERT_FALSE(isReadingValid(5, 1000));      // raw must be > 5
    TEST_ASSERT_TRUE(isReadingValid(6, 1000));
    TEST_ASSERT_TRUE(isReadingValid(4089, 1000));
    TEST_ASSERT_FALSE(isReadingValid(4090, 1000));   // raw must be < 4090
    TEST_ASSERT_FALSE(isReadingValid(2000, 0));      // mV must be > 0
    TEST_ASSERT_TRUE(isReadingValid(2000, 3300));    // mV <= 3300
    TEST_ASSERT_FALSE(isReadingValid(2000, 3301));
}

void test_valid_fraction_boundary() {
    TEST_ASSERT_FALSE(meetsValidFraction(17, 30));   // 56.7%
    TEST_ASSERT_TRUE(meetsValidFraction(18, 30));    // exactly 60%
    TEST_ASSERT_FALSE(meetsValidFraction(0, 0));
}

void test_all_valid_uncalibrated() {
    std::string j = build(makeWindow(30, 0, 0, 0), uncalibrated());
    JsonDocument d = parse(j);
    TEST_ASSERT_EQUAL(1, (int)d["v"]);
    TEST_ASSERT_EQUAL_STRING("badulla", d["site"]);
    TEST_ASSERT_EQUAL_STRING("test", d["pump_id"]);
    TEST_ASSERT_EQUAL_STRING("a2", d["node"]);
    TEST_ASSERT_EQUAL_STRING("telemetry", d["type"]);
    TEST_ASSERT_EQUAL_STRING("2026-10-18T15:30:30.000Z", d["ts"]);
    TEST_ASSERT_EQUAL(42, (int)d["seq"]);
    TEST_ASSERT_EQUAL(1260, (int)d["up_s"]);
    TEST_ASSERT_EQUAL(30, (int)d["data"]["window_s"]);
    TEST_ASSERT_EQUAL(30, (int)d["data"]["samples"]);
    TEST_ASSERT_EQUAL(30, (int)d["data"]["ph_n"]);
    TEST_ASSERT_TRUE(d["data"]["ph_valid"].as<bool>());
    TEST_ASSERT_FALSE(d["data"]["ph_calibrated"].as<bool>());
    TEST_ASSERT_EQUAL_DOUBLE(2048.0, d["data"]["ph_raw"].as<double>());
    TEST_ASSERT_EQUAL_DOUBLE(1650.0, d["data"]["ph_mv"].as<double>());
    TEST_ASSERT_EQUAL_DOUBLE(1500.0, d["data"]["turbidity_raw"].as<double>());
    TEST_ASSERT_EQUAL_DOUBLE(725.0,  d["data"]["tds_mv"].as<double>());
    TEST_ASSERT_EQUAL(0, (int)d["data"]["flow_pulses"]);
    TEST_ASSERT_TRUE(d["data"]["flow_valid"].as<bool>());
    TEST_ASSERT_FALSE(d["data"]["flow_calibrated"].as<bool>());
}

// Value kinds, checked on the parsed JSON (numbers may print without a decimal
// point, e.g. 2048.0 -> 2048, so the text form is deliberately NOT compared):
// measurements are numbers, counts are integral numbers, flags are booleans.
void test_key_types_parsed() {
    std::string j = build(makeWindow(30, 0, 0, 0), uncalibrated());
    TEST_MESSAGE(j.c_str());
    JsonDocument d = parse(j);
    JsonObject data = d["data"].as<JsonObject>();
    const char* numbers[] = { "ph_raw", "ph_mv", "turbidity_raw", "turbidity_mv", "tds_raw", "tds_mv" };
    for (const char* k : numbers) {
        TEST_ASSERT_TRUE_MESSAGE(data[k].is<double>() && !data[k].is<bool>(), k);
    }
    const char* ints[] = { "window_s", "samples", "ph_n", "turbidity_n", "tds_n", "flow_pulses" };
    for (const char* k : ints) {
        TEST_ASSERT_TRUE_MESSAGE(data[k].is<uint32_t>() && !data[k].is<bool>(), k);
    }
    TEST_ASSERT_TRUE(d["seq"].is<uint32_t>());
    TEST_ASSERT_TRUE(d["up_s"].is<uint32_t>());
    const char* bools[] = { "ph_valid", "turbidity_valid", "tds_valid", "ph_calibrated",
                            "turbidity_calibrated", "tds_calibrated", "flow_valid", "flow_calibrated" };
    for (const char* k : bools) {
        TEST_ASSERT_TRUE_MESSAGE(data[k].is<bool>(), k);
    }
}

void test_partial_validity_mean_of_valid_only() {
    // 10 bad pH readings out of 30 -> 20 valid (67%), still above 60%.
    WindowAccumulator acc;
    for (int i = 0; i < 30; i++) {
        int raw[3];
        uint32_t mv[3];
        if (i < 10) { raw[0] = 0; mv[0] = 0; }                // failed
        else        { raw[0] = 2000 + (i % 2) * 100; mv[0] = 1600 + (i % 2) * 100; }
        raw[1] = 1500; mv[1] = 1209; raw[2] = 900; mv[2] = 725;
        acc.addSample(raw, mv, 0);
    }
    WindowResult w = acc.finalize();
    TEST_ASSERT_TRUE(w.ph.valid);
    TEST_ASSERT_EQUAL(20, w.ph.n);
    // i = 10..29: ten readings at 2000/1600 (even i), ten at 2100/1700 (odd i)
    TEST_ASSERT_EQUAL_DOUBLE(2050.0, w.ph.rawMean);
    TEST_ASSERT_EQUAL_DOUBLE(1650.0, w.ph.mvMean);
    JsonDocument d = parse(build(w, uncalibrated()));
    TEST_ASSERT_EQUAL(20, (int)d["data"]["ph_n"]);
    TEST_ASSERT_EQUAL(30, (int)d["data"]["samples"]);
    TEST_ASSERT_EQUAL_DOUBLE(2050.0, d["data"]["ph_raw"].as<double>());
}

void test_sensor_below_threshold_is_omitted_others_unaffected() {
    // pH: 13 bad of 30 -> 17 valid (56.7%) -> invalid. Turbidity/TDS fine.
    std::string j = build(makeWindow(30, 13, 0, 0), uncalibrated());
    JsonDocument d = parse(j);
    TEST_ASSERT_FALSE(d["data"]["ph_valid"].as<bool>());
    TEST_ASSERT_EQUAL(17, (int)d["data"]["ph_n"]);
    TEST_ASSERT_TRUE(d["data"]["ph_raw"].isNull());      // omitted
    TEST_ASSERT_TRUE(d["data"]["ph_mv"].isNull());
    TEST_ASSERT_TRUE(j.find("\"ph_raw\"") == std::string::npos);   // not even null
    TEST_ASSERT_TRUE(j.find("null") == std::string::npos);
    TEST_ASSERT_TRUE(d["data"]["turbidity_valid"].as<bool>());
    TEST_ASSERT_TRUE(d["data"]["tds_valid"].as<bool>());
    TEST_ASSERT_FALSE(d["data"]["turbidity_raw"].isNull());
    TEST_ASSERT_TRUE(d["data"]["flow_valid"].as<bool>());
}

void test_exactly_60_percent_is_valid() {
    JsonDocument d = parse(build(makeWindow(30, 12, 0, 0), uncalibrated()));   // 18 valid
    TEST_ASSERT_TRUE(d["data"]["ph_valid"].as<bool>());
    TEST_ASSERT_EQUAL(18, (int)d["data"]["ph_n"]);
}

void test_uncalibrated_never_reports_unit_values() {
    std::string j = build(makeWindow(30, 0, 0, 0, 3), uncalibrated());
    TEST_ASSERT_TRUE(j.find("\"ph\":") == std::string::npos);
    TEST_ASSERT_TRUE(j.find("turbidity_ntu") == std::string::npos);
    TEST_ASSERT_TRUE(j.find("tds_ppm") == std::string::npos);
    TEST_ASSERT_TRUE(j.find("flow_lpm") == std::string::npos);
    TEST_ASSERT_EQUAL_STRING("90", rawText(j, "flow_pulses").c_str());
}

void test_calibrated_adds_unit_values() {
    std::string j = build(makeWindow(30, 0, 0, 0, 15), fullyCalibrated());
    TEST_MESSAGE(j.c_str());
    JsonDocument d = parse(j);
    // ph: mV 1650 on (1000->4, 2000->10) = 4 + 0.006*650 = 7.9
    TEST_ASSERT_TRUE(d["data"]["ph_calibrated"].as<bool>());
    TEST_ASSERT_DOUBLE_WITHIN(1e-6, 7.9, d["data"]["ph"].as<double>());
    // turbidity: mV 1209 on (500->0, 2500->1000) = 0.5*709 = 354.5
    TEST_ASSERT_EQUAL_DOUBLE(354.5, d["data"]["turbidity_ntu"].as<double>());
    // tds: 725 mV * 0.5
    TEST_ASSERT_EQUAL_DOUBLE(362.5, d["data"]["tds_ppm"].as<double>());
    // flow: 450 pulses over 30 s, K = 450/L -> 1 L per 30 s = 2 L/min
    TEST_ASSERT_TRUE(d["data"]["flow_calibrated"].as<bool>());
    TEST_ASSERT_EQUAL_DOUBLE(2.0, d["data"]["flow_lpm"].as<double>());
    TEST_ASSERT_EQUAL(450, (int)d["data"]["flow_pulses"]);
    // raw values are still sent when calibrated
    TEST_ASSERT_FALSE(d["data"]["ph_raw"].isNull());
}

void test_calibrated_but_invalid_window_omits_value() {
    JsonDocument d = parse(build(makeWindow(30, 20, 0, 0), fullyCalibrated()));
    TEST_ASSERT_TRUE(d["data"]["ph_calibrated"].as<bool>());   // state, not window quality
    TEST_ASSERT_FALSE(d["data"]["ph_valid"].as<bool>());
    TEST_ASSERT_TRUE(d["data"]["ph"].isNull());
    TEST_ASSERT_FALSE(d["data"]["turbidity_ntu"].isNull());
}

void test_calibration_flag_off_overrides_configured_curves() {
    CalConfig c = fullyCalibrated();
    c.enabled = false;   // the single master flag
    std::string j = build(makeWindow(30, 0, 0, 0, 15), c);
    TEST_ASSERT_TRUE(j.find("turbidity_ntu") == std::string::npos);
    TEST_ASSERT_TRUE(j.find("flow_lpm") == std::string::npos);
    TEST_ASSERT_EQUAL_STRING("false", rawText(j, "ph_calibrated").c_str());
}

void test_flow_zero_vs_omitted() {
    // Calibrated, measured, no pulses -> flow_lpm is a real 0.
    {
        std::string j = build(makeWindow(30, 0, 0, 0, 0), fullyCalibrated());
        JsonDocument d = parse(j);
        TEST_ASSERT_FALSE(d["data"]["flow_lpm"].isNull());
        TEST_ASSERT_EQUAL_DOUBLE(0.0, d["data"]["flow_lpm"].as<double>());
        TEST_ASSERT_TRUE(d["data"]["flow_lpm"].is<double>());   // a number, not null/absent
        TEST_ASSERT_EQUAL(0, (int)d["data"]["flow_pulses"]);
    }
    // Uncalibrated (no K-factor) -> omitted, pulses still sent.
    {
        std::string j = build(makeWindow(30, 0, 0, 0, 0), uncalibrated());
        TEST_ASSERT_TRUE(j.find("flow_lpm") == std::string::npos);
        TEST_ASSERT_EQUAL_STRING("0", rawText(j, "flow_pulses").c_str());
    }
    // Calibrated but not enough readings -> flow not measured -> omitted, never 0.
    {
        std::string j = build(makeWindow(17, 0, 0, 0, 0), fullyCalibrated());   // 17 < 18 of 30
        JsonDocument d = parse(j);
        TEST_ASSERT_FALSE(d["data"]["flow_valid"].as<bool>());
        TEST_ASSERT_TRUE(j.find("flow_lpm") == std::string::npos);
        TEST_ASSERT_TRUE(j.find("\"flow_pulses\"") != std::string::npos);
    }
}

void test_data_is_flat_and_never_null() {
    CalConfig cfgs[2] = { uncalibrated(), fullyCalibrated() };
    WindowResult wins[3] = { makeWindow(30, 0, 0, 0, 5), makeWindow(30, 20, 20, 20, 5), makeWindow(5, 0, 0, 0, 0) };
    for (auto& cc : cfgs) for (auto& w : wins) {
        std::string j = build(w, cc);
        JsonDocument d = parse(j);
        JsonObject data = d["data"].as<JsonObject>();
        TEST_ASSERT_TRUE(data.size() > 0);
        for (JsonPair kv : data) {
            JsonVariant v = kv.value();
            TEST_ASSERT_FALSE_MESSAGE(v.isNull(), kv.key().c_str());
            TEST_ASSERT_FALSE_MESSAGE(v.is<JsonObject>() || v.is<JsonArray>(), kv.key().c_str());
            TEST_ASSERT_FALSE_MESSAGE(v.is<const char*>(), kv.key().c_str());   // numbers/bools only
        }
        TEST_ASSERT_TRUE(j.find("null") == std::string::npos);
    }
}

void test_same_key_same_type_across_messages() {
    // Every key present in both a healthy and a degraded message must have the same
    // JSON kind (boolean vs number), and integral keys must stay integral.
    std::string a = build(makeWindow(30, 0, 0, 0, 5), fullyCalibrated());
    std::string b = build(makeWindow(30, 20, 20, 20, 0), fullyCalibrated());
    JsonDocument da = parse(a), db = parse(b);
    for (JsonPair kv : da["data"].as<JsonObject>()) {
        const char* k = kv.key().c_str();
        if (db["data"][k].isNull()) continue;
        TEST_ASSERT_EQUAL_MESSAGE(da["data"][k].is<bool>(), db["data"][k].is<bool>(), k);
        TEST_ASSERT_EQUAL_MESSAGE(da["data"][k].is<double>(), db["data"][k].is<double>(), k);
    }
    // Only these keys are always integral; every other numeric key is a float
    // that may print without a decimal point (consumers must treat it as float).
    const char* ints[] = { "window_s", "samples", "ph_n", "turbidity_n", "tds_n", "flow_pulses" };
    for (const char* k : ints) {
        TEST_ASSERT_TRUE_MESSAGE(da["data"][k].is<uint32_t>() && db["data"][k].is<uint32_t>(), k);
    }
}

void test_payload_size_fits_buffer() {
    // Worst case: non-integral (longest) values, max-width counters, max-width pulses.
    WindowAccumulator acc;
    for (int i = 0; i < 30; i++) {
        int raw[3] = { 4001 + (i % 3), 3999 - (i % 7), 4033 + (i % 5) };
        uint32_t mv[3] = { 3123 + (i % 3), 3099 + (i % 7), 3201 + (i % 5) };
        acc.addSample(raw, mv, 4000000);
    }
    WindowResult w = acc.finalize();
    Envelope e = { SITE_ID, PUMP_ID, NODE_ID, "2026-10-18T15:30:30.000Z", 4294967295u, 4294967295u };
    char buf[MQTT_BUFFER_SIZE];
    size_t uncal = buildTelemetryJson(buf, sizeof buf, e, w, calibrate(w, uncalibrated()));
    size_t cal   = buildTelemetryJson(buf, sizeof buf, e, w, calibrate(w, fullyCalibrated()));
    char msg[160];
    snprintf(msg, sizeof msg,
             "max payload bytes: uncalibrated=%u, fully calibrated=%u, limit=%u (MQTT_BUFFER_SIZE=%u)",
             (unsigned)uncal, (unsigned)cal, (unsigned)TELEMETRY_MAX_PAYLOAD, (unsigned)MQTT_BUFFER_SIZE);
    TEST_MESSAGE(msg);
    TEST_ASSERT_GREATER_THAN(0, uncal);
    TEST_ASSERT_GREATER_THAN(uncal, cal);
    TEST_ASSERT_LESS_OR_EQUAL(TELEMETRY_MAX_PAYLOAD, cal);
}

void test_too_small_buffer_returns_zero() {
    char tiny[64];
    Envelope e = { SITE_ID, PUMP_ID, NODE_ID, "2026-10-18T15:30:30.000Z", 1, 1 };
    WindowResult w = makeWindow(30, 0, 0, 0);
    TEST_ASSERT_EQUAL(0, buildTelemetryJson(tiny, sizeof tiny, e, w, calibrate(w, uncalibrated())));
}

void test_topics_built_from_constants() {
    TEST_ASSERT_EQUAL_STRING("nwsdb/badulla/test/a2/telemetry", TOPIC_TELEMETRY);
    TEST_ASSERT_EQUAL_STRING("nwsdb/badulla/test/a2/status", TOPIC_STATUS);
    TEST_ASSERT_EQUAL_STRING("a2_test", MQTT_CLIENT_ID);
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_reading_validity_boundaries);
    RUN_TEST(test_valid_fraction_boundary);
    RUN_TEST(test_all_valid_uncalibrated);
    RUN_TEST(test_key_types_parsed);
    RUN_TEST(test_partial_validity_mean_of_valid_only);
    RUN_TEST(test_sensor_below_threshold_is_omitted_others_unaffected);
    RUN_TEST(test_exactly_60_percent_is_valid);
    RUN_TEST(test_uncalibrated_never_reports_unit_values);
    RUN_TEST(test_calibrated_adds_unit_values);
    RUN_TEST(test_calibrated_but_invalid_window_omits_value);
    RUN_TEST(test_calibration_flag_off_overrides_configured_curves);
    RUN_TEST(test_flow_zero_vs_omitted);
    RUN_TEST(test_data_is_flat_and_never_null);
    RUN_TEST(test_same_key_same_type_across_messages);
    RUN_TEST(test_payload_size_fits_buffer);
    RUN_TEST(test_too_small_buffer_returns_zero);
    RUN_TEST(test_topics_built_from_constants);
    return UNITY_END();
}
