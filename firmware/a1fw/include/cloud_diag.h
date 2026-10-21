#pragma once
// CadenceGuard A1 — live diagnostics publisher (independent of the Pi path).
//
// Once per second, publishes a small JSON summary of the latest sensor
// readings straight to a cloud MQTT broker over TLS. Completely separate
// from MqttTransport: own WiFiClientSecure, own PubSubClient, own task.
// It only *reads* shared state (gFeatures under gFeatMutex, lastTempC) and
// reuses the WiFi connection and NTP clock that MqttTransport / mqttTask own.
//
// Include in main.cpp AFTER feature_task.h and the lastTempC /
// tempSensorFound globals.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <math.h>
#include <time.h>

#include "secrets_cloud.h"     // CLOUD_MQTT_PASSWORD (gitignored)
#include "isrg_root_x1.h"      // ISRG_ROOT_X1_PEM
#include "ntp_time.h"

#define CLOUD_BROKER_HOST   "cadenceguard.duckdns.org"
#define CLOUD_BROKER_PORT   8883
#define CLOUD_MQTT_USER     "esp32"
#define CLOUD_TOPIC_STATUS  "nwsdb/badulla/pump1/a1/status"
#define CLOUD_TOPIC_DIAG    "nwsdb/badulla/pump1/a1/diag"
#define CLOUD_KEEPALIVE_S   15
#define CLOUD_PUBLISH_MS    1000

// The current channel is only available as raw ADC counts (no calibration
// yet), so "cur" is published as null (it must be amps). Set to 1 to publish
// the raw-count RMS in that field instead — NOT amps.
#ifndef CLOUD_DIAG_CUR_RAW_COUNTS
#define CLOUD_DIAG_CUR_RAW_COUNTS 0
#endif

extern volatile float lastTempC;
extern volatile bool tempSensorFound;

inline void cloudDiagPutFloat(JsonDocument& doc, const char* key, double v, bool valid) {
    if (valid && isfinite(v)) doc[key] = (float)v;
    else doc[key] = nullptr;
}

inline void cloudDiagTask(void* arg) {
    static WiFiClientSecure tls;
    static PubSubClient mqtt(tls);
    static FeatureSet snap;     // static: keeps it off the task stack

    tls.setCACert(ISRG_ROOT_X1_PEM);   // full chain validation, no setInsecure()
    tls.setTimeout(5);                 // seconds; bounds connect/handshake stalls
    mqtt.setServer(CLOUD_BROKER_HOST, CLOUD_BROKER_PORT);
    mqtt.setKeepAlive(CLOUD_KEEPALIVE_S);
    mqtt.setSocketTimeout(5);
    mqtt.setBufferSize(384);

    char clientId[32];
    snprintf(clientId, sizeof(clientId), "a1-esp32-%012llx",
             (unsigned long long)ESP.getEfuseMac());
    Serial.printf("[CLOUD] task started, client id %s\n", clientId);

    bool wifiWasUp = false, timeWasSynced = false;
    uint32_t retryMs = 5000;
    uint32_t lastAttempt = 0, lastPublish = 0, publishOk = 0;
    bool haveAttempted = false;

    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(100));

        // ---- WiFi (owned by MqttTransport; we only watch it) ----
        bool wifiUp = WiFi.status() == WL_CONNECTED;
        if (wifiUp != wifiWasUp) {
            wifiWasUp = wifiUp;
            if (wifiUp) Serial.printf("[CLOUD] WiFi up, RSSI %d dBm\n", WiFi.RSSI());
            else {
                Serial.println("[CLOUD] WiFi down, waiting");
                tls.stop();
            }
        }
        if (!wifiUp) continue;

        // ---- Clock (NTP started by mqttTask; TLS validation needs it) ----
        bool synced = ntpTimeIsSynced();
        if (synced != timeWasSynced) {
            timeWasSynced = synced;
            Serial.println(synced ? "[CLOUD] time synced" : "[CLOUD] time not synced");
        }
        if (!synced) continue;

        // ---- Broker connection (retry with backoff, never blocks others) ----
        if (!mqtt.connected()) {
            uint32_t now = millis();
            if (haveAttempted && now - lastAttempt < retryMs) continue;
            haveAttempted = true;
            lastAttempt = now;
            Serial.printf("[CLOUD] MQTT connecting to %s:%d...\n",
                          CLOUD_BROKER_HOST, CLOUD_BROKER_PORT);
            bool ok = mqtt.connect(clientId, CLOUD_MQTT_USER, CLOUD_MQTT_PASSWORD,
                                   CLOUD_TOPIC_STATUS, 1, true, "offline", true);
            if (ok) {
                mqtt.publish(CLOUD_TOPIC_STATUS, "online", true);
                Serial.println("[CLOUD] MQTT connected, status=online");
                retryMs = 5000;
            } else {
                char tlsErr[96] = "";
                tls.lastError(tlsErr, sizeof(tlsErr));
                Serial.printf("[CLOUD] MQTT connect failed, state=%d tls='%s' (retry %lu s)\n",
                              mqtt.state(), tlsErr, (unsigned long)(retryMs / 1000));
                if (retryMs < 60000) retryMs *= 2;
                continue;
            }
        }

        mqtt.loop();

        // ---- 1 Hz publish ----
        uint32_t now = millis();
        if (now - lastPublish < CLOUD_PUBLISH_MS) continue;
        lastPublish = now;

        snap.any = false;
        if (gFeatMutex && xSemaphoreTake(gFeatMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
            snap = gFeatures;
            xSemaphoreGive(gFeatMutex);
        }

        // accel: three-axis vibration RMS in g, sqrt(std_x^2 + std_y^2 + std_z^2).
        // Uses the mean-removed std (not .rms, which includes ~1 g gravity).
        bool accelOk = snap.any && snap.accelValid[0] && snap.accelValid[1] && snap.accelValid[2];
        double accel = 0;
        if (accelOk) {
            accel = sqrt(snap.accel[0].std * snap.accel[0].std +
                         snap.accel[1].std * snap.accel[1].std +
                         snap.accel[2].std * snap.accel[2].std);
        }
        float tempC = lastTempC;
        bool tempOk = tempSensorFound && !isnan(tempC);

        JsonDocument doc;
        doc["ts"] = (uint32_t)time(nullptr);
        cloudDiagPutFloat(doc, "accel", accel, accelOk);
        doc["mic"] = nullptr;   // no dB level is computed anywhere yet (see summary)
        cloudDiagPutFloat(doc, "ae", snap.any ? snap.ae.cps : 0, snap.any && snap.aeValid);
#if CLOUD_DIAG_CUR_RAW_COUNTS
        cloudDiagPutFloat(doc, "cur", snap.any ? snap.current.rms_raw : 0, snap.any && snap.currentValid);
#else
        doc["cur"] = nullptr;   // uncalibrated ADC counts, not amps
#endif
        cloudDiagPutFloat(doc, "temp", tempC, tempOk);
        doc["rssi"] = WiFi.RSSI();
        doc["heap"] = (uint32_t)ESP.getFreeHeap();
        doc["up"] = (uint32_t)(millis() / 1000);

        char buf[256];
        size_t n = serializeJson(doc, buf, sizeof(buf));
        bool ok = mqtt.publish(CLOUD_TOPIC_DIAG, (const uint8_t*)buf, n, false);
        if (!ok) {
            Serial.printf("[CLOUD] publish FAILED (state=%d)\n", mqtt.state());
        } else if (++publishOk % 10 == 1) {   // first, then every 10 s
            Serial.printf("[CLOUD] publish OK: %s\n", buf);
        }
    }
}
