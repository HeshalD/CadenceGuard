#pragma once
// Cloud "live diagnostics" publisher: TLS MQTT to the public broker.
// Separate from the local telemetry path (mqtt_config.h), which is untouched.
// The password lives in cloud_secrets.h (gitignored).

#define CLOUD_MQTT_HOST        "cadenceguard.duckdns.org"
#define CLOUD_MQTT_PORT        8883
#define CLOUD_MQTT_USERNAME    "esp32a2"
#define CLOUD_CLIENT_ID_PREFIX "a2-esp32-"      // + hex of the efuse MAC

// Cloud topics use pump1 (broker ACLs and the web page); the local ones use "test".
#define CLOUD_TOPIC_PREFIX     "nwsdb/badulla/pump1/a2"
#define CLOUD_TOPIC_DIAG       CLOUD_TOPIC_PREFIX "/diag"
#define CLOUD_TOPIC_STATUS     CLOUD_TOPIC_PREFIX "/status"

#define CLOUD_KEEPALIVE_S         15
#define CLOUD_PUBLISH_INTERVAL_MS 1000
#define CLOUD_RECONNECT_MIN_MS    5000
#define CLOUD_STALE_MS            10000   // older sample => measurement keys are null
#define CLOUD_TASK_STACK          12288
#define CLOUD_TASK_PRIORITY       2       // below the local mqtt task (3)
#define CLOUD_TASK_CORE           0
#define CLOUD_BUFFER_SIZE         384
