#pragma once
// CadenceGuard A1 — Phase 4: on-device feature extraction task.
//
// Every FEATURE_INTERVAL_MS this pulls the latest window from each ring
// buffer in main.cpp, runs the validated feature math (a1_features.h), and
// stores the result. featuresToJson() then drops the latest result into
// the telemetry message's "data" object.
//
// Include order in main.cpp: config.h, ring_buffer.h, ArduinoJson.h, then
// this file. It relies on the ring-buffer globals main.cpp already defines
// (accelX/Y/Z, aeRaw, currentDecimated, micSamples).

#include <Arduino.h>
#include <ArduinoJson.h>
#include "a1_features.h"
#include "feature_config.h"

extern RingBuffer<float>    accelX, accelY, accelZ;
extern RingBuffer<uint16_t> aeRaw;
extern RingBuffer<float>    currentDecimated;
extern RingBuffer<int16_t>  micSamples;

struct FeatureSet {
    bool any;
    bool accelValid[3];
    feat::AccelFeatures accel[3];      // x, y, z
    bool aeValid;      feat::AeFeatures ae;
    bool micValid;     feat::MicFeatures mic;
    bool currentValid; feat::CurrentFeatures current;
    uint32_t computeMs;                // how long the last pass took
};

static FeatureSet gFeatures;           // latest result (guarded by mutex)
static SemaphoreHandle_t gFeatMutex = nullptr;

inline void featureTask(void* arg) {
    static feat::Engine engine;
    static FeatureSet work;

    const size_t accelN   = (size_t)(FEATURE_ACCEL_SECONDS   * ACCEL_SAMPLE_RATE_HZ);
    const size_t aeN      = (size_t)(FEATURE_AE_SECONDS      * AE_TARGET_SAMPLE_RATE_HZ);
    const size_t currentN = (size_t)(FEATURE_CURRENT_SECONDS * FEATURE_CURRENT_RATE_HZ);
    const size_t micN     = (size_t)(FEATURE_MIC_SECONDS     * MIC_SAMPLE_RATE_HZ);

    size_t maxN = accelN;
    if (aeN > maxN) maxN = aeN;
    if (currentN > maxN) maxN = currentN;
    if (micN > maxN) maxN = micN;

    size_t maxFftN = accelN;
    if (aeN > maxFftN) maxFftN = aeN;
    if (micN > maxFftN) maxFftN = micN;
    const size_t maxFft = feat::nextPow2(maxFftN);

    float*    fbuf   = (float*)   feat::allocBig(maxN * sizeof(float));
    uint16_t* u16buf = (uint16_t*)feat::allocBig(aeN  * sizeof(uint16_t));
    int16_t*  i16buf = (int16_t*) feat::allocBig(micN * sizeof(int16_t));

    gFeatMutex = xSemaphoreCreateMutex();

    if (!engine.begin(maxN, maxFft) || !fbuf || !u16buf || !i16buf || !gFeatMutex) {
        Serial.println("[FEAT] FATAL: buffer allocation failed (check PSRAM config)");
        vTaskDelete(NULL);
        return;
    }
    Serial.printf("[FEAT] ready: accel %u, ae %u, current %u, mic %u samples; FFT up to %u\n",
                  (unsigned)accelN, (unsigned)aeN, (unsigned)currentN,
                  (unsigned)micN, (unsigned)maxFft);

    vTaskDelay(pdMS_TO_TICKS(FEATURE_STARTUP_DELAY_MS));

    for (;;) {
        uint32_t t0 = millis();
        memset(&work, 0, sizeof(work));

        // Accelerometer x, y, z
        RingBuffer<float>* axes[3] = { &accelX, &accelY, &accelZ };
        for (int a = 0; a < 3; a++) {
            size_t got = axes[a]->popLatest(fbuf, accelN);
            if (got == accelN) {
                work.accelValid[a] =
                    engine.computeAccel(fbuf, accelN, (float)ACCEL_SAMPLE_RATE_HZ, work.accel[a]);
            }
        }

        // AE (uint16 counts -> float, exactly as the captured .npy data was)
        {
            size_t got = aeRaw.popLatest(u16buf, aeN);
            if (got == aeN) {
                for (size_t i = 0; i < aeN; i++) fbuf[i] = (float)u16buf[i];
                work.aeValid = engine.computeAe(fbuf, aeN, (float)AE_TARGET_SAMPLE_RATE_HZ, work.ae);
            }
        }

        // Current (already float, averaged counts)
        {
            size_t got = currentDecimated.popLatest(fbuf, currentN);
            if (got == currentN) {
                feat::Engine::computeCurrent(fbuf, currentN, work.current);
                work.currentValid = true;
            }
        }

        // Mic (int16 -> float)
        {
            size_t got = micSamples.popLatest(i16buf, micN);
            if (got == micN) {
                for (size_t i = 0; i < micN; i++) fbuf[i] = (float)i16buf[i];
                work.micValid = engine.computeMic(fbuf, micN, (float)MIC_SAMPLE_RATE_HZ, work.mic);
            }
        }

        work.computeMs = millis() - t0;
        work.any = work.accelValid[0] || work.accelValid[1] || work.accelValid[2] ||
                   work.aeValid || work.micValid || work.currentValid;

        if (xSemaphoreTake(gFeatMutex, portMAX_DELAY) == pdTRUE) {
            gFeatures = work;
            xSemaphoreGive(gFeatMutex);
        }

        Serial.printf("[FEAT] pass done in %lu ms  (accel %d%d%d  ae %d  current %d  mic %d)\n",
                      (unsigned long)work.computeMs,
                      work.accelValid[0], work.accelValid[1], work.accelValid[2],
                      work.aeValid, work.currentValid, work.micValid);

        vTaskDelay(pdMS_TO_TICKS(FEATURE_INTERVAL_MS));
    }
}

// ---------------------------------------------------------------------
// JSON output. Key names are identical to the Python reference
// (feature_extraction.py), so the same names run Python -> ESP32 -> Influx.
// A feature that couldn't be computed (window not full yet, etc.) is
// OMITTED, never written as 0 — per the gateway contract's failed-sensor
// rule. Non-finite values are omitted too.
// ---------------------------------------------------------------------
inline void featPut(JsonObject& d, const String& key, double v) {
    if (isfinite(v)) d[key] = v;
}

// Returns false (and writes nothing) if no features have been computed yet.
inline bool featuresToJson(JsonObject data) {
    if (!gFeatMutex) return false;

    static FeatureSet snap;   // static: keeps ~700 B off the task stack
    if (xSemaphoreTake(gFeatMutex, pdMS_TO_TICKS(100)) != pdTRUE) return false;
    snap = gFeatures;
    xSemaphoreGive(gFeatMutex);
    if (!snap.any) return false;

    static const char axisName[3] = { 'x', 'y', 'z' };
    for (int a = 0; a < 3; a++) {
        if (!snap.accelValid[a]) continue;
        const feat::AccelFeatures& f = snap.accel[a];
        String p = String("accel_") + axisName[a] + "_";
        featPut(data, p + "mean",             f.mean);
        featPut(data, p + "variance",         f.variance);
        featPut(data, p + "std",              f.std);
        featPut(data, p + "skewness",         f.skewness);
        featPut(data, p + "kurtosis",         f.kurtosis);
        featPut(data, p + "rms",              f.rms);
        featPut(data, p + "rss",              f.rss);
        featPut(data, p + "ss",               f.ss);
        featPut(data, p + "shape_factor",     f.shape_factor);
        featPut(data, p + "impulse_factor",   f.impulse_factor);
        featPut(data, p + "crest_factor",     f.crest_factor);
        featPut(data, p + "band_low_energy",  f.band_low_energy);
        featPut(data, p + "band_mid_energy",  f.band_mid_energy);
        featPut(data, p + "band_high_energy", f.band_high_energy);
    }
    if (snap.aeValid) {
        featPut(data, "ae_cps",            snap.ae.cps);
        featPut(data, "ae_threshold_used", snap.ae.threshold_used);  // placeholder, see a1_features.h
        featPut(data, "ae_band_low",       snap.ae.band_low);
        featPut(data, "ae_band_mid",       snap.ae.band_mid);
        featPut(data, "ae_band_high",      snap.ae.band_high);
    }
    if (snap.micValid) {
        featPut(data, "mic_band_low",  snap.mic.band_low);
        featPut(data, "mic_band_mid",  snap.mic.band_mid);
        featPut(data, "mic_band_high", snap.mic.band_high);
        featPut(data, "mic_spectral_centroid_hz", snap.mic.spectral_centroid_hz);
    }
    if (snap.currentValid) {
        // Raw ADC counts. Deliberately NOT named current_rms_a: that key
        // means amps in the gateway contract, and no calibration exists yet.
        featPut(data, "current_rms_raw",  snap.current.rms_raw);
        featPut(data, "current_mean_raw", snap.current.mean_raw);
    }
    return true;
}
