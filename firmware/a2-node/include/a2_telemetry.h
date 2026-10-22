#pragma once
// Glue between the sampler (Arduino loop task) and the network.
//
//   loop task (core 1)                      mqtt task (core 0)
//   ------------------                      ------------------
//   window finished -> build JSON --queue-> peek, publish, remove on success
//
// ALL MQTT/WiFi calls live in mqttTask(). The sampler never touches the
// network: it only builds finished messages and pushes them on the queue.

#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>

#include "mqtt_secrets.h"   // gitignored: WIFI_SSID/PASSWORD, MQTT_USERNAME/PASSWORD
#include "mqtt_config.h"
#include "ntp_time.h"
#include "mqtt_transport.h"
#include "a2_aggregate.h"
#include "a2_payload.h"
#include "a2_calibration.h"

struct TelemetryMsg {
    uint16_t len;
    char     json[MQTT_BUFFER_SIZE];
};

static QueueHandle_t  gTelemetryQueue = nullptr;
static MqttTransport  gTransport;     // touched ONLY from mqttTask()
static uint32_t       gSeq = 0;       // touched only from the sampler
static uint32_t       gDropped = 0;   // queue-full drops, sampler only
static size_t         gMaxPayloadSeen = 0;

// ---- MQTT task: the single owner of WiFi + PubSubClient ----
inline void mqttTask(void*) {
    ntpTimeBegin(NTP_SERVER_1, NTP_SERVER_2);
    gTransport.begin(WIFI_SSID, WIFI_PASSWORD, MQTT_BROKER_IP, MQTT_BROKER_PORT,
                     MQTT_CLIENT_ID, MQTT_USERNAME, MQTT_PASSWORD, TOPIC_STATUS);

    static TelemetryMsg msg;   // static: keeps 1 KB off the task stack
    for (;;) {
        gTransport.loop();

        // A message leaves the queue only after publish() returned true.
        // On failure it stays queued and is retried after reconnect.
        while (gTransport.connected() &&
               xQueuePeek(gTelemetryQueue, &msg, 0) == pdTRUE) {
            if (!gTransport.publish(TOPIC_TELEMETRY, msg.json, msg.len)) {
                Serial.println("[MQTT] publish FAILED, keeping message for retry");
                break;
            }
            xQueueReceive(gTelemetryQueue, &msg, 0);
            Serial.printf("[MQTT] published %u B to %s\n", (unsigned)msg.len, TOPIC_TELEMETRY);
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

inline void telemetryBegin() {
    gTelemetryQueue = xQueueCreate(TELEMETRY_QUEUE_DEPTH, sizeof(TelemetryMsg));
    if (!gTelemetryQueue) {
        Serial.println("[TELEM] FATAL: queue allocation failed");
        return;
    }
    xTaskCreatePinnedToCore(mqttTask, "mqtt", MQTT_TASK_STACK, NULL, 3, NULL, 0);
}

// Called by the sampler when a 30 s window is complete. Never blocks.
inline void telemetryPublishWindow(const a2::WindowResult& w) {
    if (!gTelemetryQueue) return;

    if (!ntpTimeIsSynced()) {
        Serial.println("[TELEM] waiting for NTP sync: window discarded, still sampling");
        return;
    }

    static TelemetryMsg msg;   // sampler task only
    char ts[32];
    ntpGetIso8601Utc(ts, sizeof ts);   // ts = end of the window

    a2::Envelope env = { SITE_ID, PUMP_ID, NODE_ID, ts, gSeq, millis() / 1000 };
    a2::CalibratedWindow cal = a2::calibrate(w, a2CalConfig());

    size_t n = a2::buildTelemetryJson(msg.json, TELEMETRY_MAX_PAYLOAD + 1, env, w, cal);
    gSeq++;   // consumed even if dropped below, so the gap shows in seq
    if (n == 0) {
        Serial.printf("[TELEM] payload larger than %u B: dropped\n", (unsigned)TELEMETRY_MAX_PAYLOAD);
        return;
    }
    msg.len = (uint16_t)n;
    if (n > gMaxPayloadSeen) gMaxPayloadSeen = n;

#if PRINT_PAYLOAD_TO_SERIAL
    Serial.printf("[TELEM] payload (%u B, max seen %u B): %s\n",
                  (unsigned)n, (unsigned)gMaxPayloadSeen, msg.json);
#endif

    if (xQueueSend(gTelemetryQueue, &msg, 0) != pdTRUE) {
        gDropped++;   // queue full: newest dropped, older messages keep their order
        Serial.printf("[TELEM] queue full: dropped seq %u (total dropped %u)\n",
                      (unsigned)(gSeq - 1), (unsigned)gDropped);
    }
}
