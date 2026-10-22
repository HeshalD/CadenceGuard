#pragma once
// Cloud live-diagnostics publisher: its own task (core 0, priority below the
// local mqtt task), its own WiFiClientSecure + PubSubClient. It reuses the WiFi
// connection and NTP clock owned by the local mqtt task and never starts WiFi.
// It only reads the shared snapshot, so it cannot delay the sampler.

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <time.h>

#include "cloud_secrets.h"   // gitignored: CLOUD_MQTT_PASSWORD
#include "cloud_config.h"
#include "cloud_ca.h"
#include "cloud_shared.h"
#include "ntp_time.h"

namespace cloud {

// "key":value, or "key":null for NaN.
inline int putVal(char* p, size_t n, const char* key, float v, int decimals) {
    if (isnan(v)) return snprintf(p, n, "\"%s\":null", key);
    return snprintf(p, n, "\"%s\":%.*f", key, decimals, (double)v);
}

// Sensors: turb, tds, flow, ph only (no temperature sensor on this node).
// Plus ts, rssi, heap, up as link metadata. Returns length, 0 on overflow.
inline size_t buildDiag(char* out, size_t cap, uint32_t ts, bool fresh,
                        const CloudLatest& v, int rssi, uint32_t heap, uint32_t up) {
    const float none = NAN;
    size_t n = 0;
    auto add = [&](int w) -> bool {
        if (w < 0 || (size_t)w >= cap - n) return false;
        n += (size_t)w;
        return true;
    };
    if (!add(snprintf(out + n, cap - n, "{\"ts\":%lu,", (unsigned long)ts))) return 0;
    if (!add(putVal(out + n, cap - n, "turb", fresh ? v.turbMv : none, 1))) return 0;
    if (!add(snprintf(out + n, cap - n, ","))) return 0;
    if (!add(putVal(out + n, cap - n, "tds", fresh ? v.tdsMv : none, 1))) return 0;
    if (!add(snprintf(out + n, cap - n, ","))) return 0;
    if (!add(putVal(out + n, cap - n, "flow", fresh ? v.flowPps : none, 2))) return 0;
    if (!add(snprintf(out + n, cap - n, ","))) return 0;
    if (!add(putVal(out + n, cap - n, "ph", fresh ? v.phMv : none, 1))) return 0;
    if (!add(snprintf(out + n, cap - n, ",\"rssi\":%d,\"heap\":%lu,\"up\":%lu}",
                      rssi, (unsigned long)heap, (unsigned long)up))) return 0;
    return n;
}

inline void task(void*) {
    static WiFiClientSecure tls;
    static PubSubClient mqtt;

    char clientId[40];
    snprintf(clientId, sizeof clientId, CLOUD_CLIENT_ID_PREFIX "%012llx", ESP.getEfuseMac());

    tls.setCACert(CLOUD_ROOT_CA);        // verified TLS: never setInsecure()
    tls.setTimeout(8);                   // seconds
    tls.setHandshakeTimeout(10);
    mqtt.setClient(tls);
    mqtt.setServer(CLOUD_MQTT_HOST, CLOUD_MQTT_PORT);
    mqtt.setKeepAlive(CLOUD_KEEPALIVE_S);
    mqtt.setSocketTimeout(5);
    if (!mqtt.setBufferSize(CLOUD_BUFFER_SIZE)) {
        Serial.println("[CLOUD] FATAL: setBufferSize failed");
        vTaskDelete(nullptr);
    }

    uint32_t lastAttempt = 0;
    uint32_t nextPublish = 0;
    bool everConnected = false;
    bool wifiLogged = false, timeLogged = false;
    char buf[CLOUD_BUFFER_SIZE];

    for (;;) {
        if (WiFi.status() != WL_CONNECTED) {
            wifiLogged = false;
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        if (!wifiLogged) {
            Serial.printf("[CLOUD] WiFi up, IP %s\n", WiFi.localIP().toString().c_str());
            wifiLogged = true;
        }
        // Certificate validation needs a real clock.
        if (!ntpTimeIsSynced()) {
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        if (!timeLogged) {
            Serial.printf("[CLOUD] time synced, unix %ld\n", (long)time(nullptr));
            timeLogged = true;
        }

        if (!mqtt.connected()) {
            uint32_t now = millis();
            if (lastAttempt != 0 && now - lastAttempt < CLOUD_RECONNECT_MIN_MS) {
                vTaskDelay(pdMS_TO_TICKS(100));
                continue;
            }
            lastAttempt = now;
            Serial.printf("[CLOUD] connecting to %s:%d as %s...\n",
                          CLOUD_MQTT_HOST, CLOUD_MQTT_PORT, clientId);
            bool ok = mqtt.connect(clientId, CLOUD_MQTT_USERNAME, CLOUD_MQTT_PASSWORD,
                                   CLOUD_TOPIC_STATUS, 1, true, "offline");
            if (ok) {
                mqtt.publish(CLOUD_TOPIC_STATUS, "online", true);
                Serial.println("[CLOUD] MQTT connected, status=online");
                if (!everConnected) {
                    everConnected = true;
                    Serial.printf("[CLOUD] after first TLS connect: stack high-water %u B free, "
                                  "heap free %u B, min free %u B\n",
                                  (unsigned)uxTaskGetStackHighWaterMark(nullptr),
                                  (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap());
                }
                nextPublish = millis();
            } else {
                char err[96] = "";
                tls.lastError(err, sizeof err);
                Serial.printf("[CLOUD] connect failed, state=%d tls=\"%s\"\n", mqtt.state(), err);
                tls.stop();
            }
            continue;
        }

        mqtt.loop();

        if ((int32_t)(millis() - nextPublish) >= 0) {
            nextPublish += CLOUD_PUBLISH_INTERVAL_MS;
            if ((int32_t)(millis() - nextPublish) >= 0) nextPublish = millis() + CLOUD_PUBLISH_INTERVAL_MS;

            CloudLatest v;
            bool have = cloudSharedRead(v);
            bool fresh = have && v.valid && (millis() - v.sampleMs) <= CLOUD_STALE_MS;
            size_t n = buildDiag(buf, sizeof buf, (uint32_t)time(nullptr), fresh, v,
                                 WiFi.RSSI(), ESP.getFreeHeap(), millis() / 1000);
            bool ok = n > 0 && mqtt.publish(CLOUD_TOPIC_DIAG, (const uint8_t*)buf, n, false);
            Serial.printf("[CLOUD] publish %s%s\n", ok ? "ok" : "FAILED",
                          fresh ? "" : " (stale/no data: measurements null)");
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

}  // namespace cloud

inline void cloudPublisherBegin() {
    cloudSharedBegin();
    xTaskCreatePinnedToCore(cloud::task, "cloud", CLOUD_TASK_STACK, NULL,
                            CLOUD_TASK_PRIORITY, NULL, CLOUD_TASK_CORE);
}
