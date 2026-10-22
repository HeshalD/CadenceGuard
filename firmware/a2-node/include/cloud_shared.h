#pragma once
// Latest sample, handed from the sampler (loop task) to the cloud publisher.
//
// Only the sampler writes (cloudSharedUpdate, after each sample is computed).
// The flow ISR never touches this. The mutex is held only while copying a
// small struct; the writer never waits for it (a missed update is harmless,
// the next sample comes a second later).

#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

struct CloudLatest {
    uint32_t sampleMs = 0;       // millis() when the sample was stored
    bool     valid    = false;   // false until the first sample
    float    turbMv   = NAN;     // turbidity, mV, AFTER divider correction
    float    tdsMv    = NAN;     // TDS, mV (no divider)
    float    phMv     = NAN;     // pH, mV, AFTER divider correction
    float    flowPps  = NAN;     // pulses per second; NAN until a period is known
};

static CloudLatest       gCloudLatest;
static SemaphoreHandle_t gCloudMutex = nullptr;

inline void cloudSharedBegin() {
    if (!gCloudMutex) gCloudMutex = xSemaphoreCreateMutex();
}

// Sampler side: never blocks.
inline void cloudSharedUpdate(float turbMv, float tdsMv, float phMv, float flowPps) {
    if (!gCloudMutex) return;
    CloudLatest v;
    v.sampleMs = millis();
    v.valid = true;
    v.turbMv = turbMv; v.tdsMv = tdsMv; v.phMv = phMv; v.flowPps = flowPps;
    if (xSemaphoreTake(gCloudMutex, 0) == pdTRUE) {
        gCloudLatest = v;
        xSemaphoreGive(gCloudMutex);
    }
}

// Publisher side.
inline bool cloudSharedRead(CloudLatest& out) {
    if (!gCloudMutex) return false;
    if (xSemaphoreTake(gCloudMutex, pdMS_TO_TICKS(20)) != pdTRUE) return false;
    out = gCloudLatest;
    xSemaphoreGive(gCloudMutex);
    return true;
}
