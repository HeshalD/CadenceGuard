#pragma once

// A2 messaging identity. Follows the A1 standard
// (nwsdb/{site}/{pump_id}/{node}/{telemetry|status}).
// Every topic and ID below is built from these constants: never type an ID
// into a topic string elsewhere.

// ---- Gateway (Mosquitto on the Raspberry Pi, plain TCP) ----
#define MQTT_BROKER_IP   "192.168.8.50"
#define MQTT_BROKER_PORT 1883

// ---- Site / node identity ----
#define SITE_ID    "badulla"

// IMPORTANT: stays "test" until A2 calibration is real. Publishing as a
// real pump before then would write placeholder data into the bucket the
// healthy-baseline training data comes from.
#define PUMP_ID    "test"
#define NODE_ID    "a2"

#define MQTT_CLIENT_ID "a2_" PUMP_ID   // fixed and unique on the broker

// ---- Topics ----
#define TOPIC_TELEMETRY "nwsdb/" SITE_ID "/" PUMP_ID "/" NODE_ID "/telemetry"
#define TOPIC_STATUS    "nwsdb/" SITE_ID "/" PUMP_ID "/" NODE_ID "/status"

// ---- Timing ----
#define TELEMETRY_INTERVAL_MS  30000   // aligned with A1
#define MQTT_RECONNECT_MIN_MS  3000    // minimum gap between WiFi/MQTT attempts

// ---- NTP ----
#define NTP_SERVER_1 "pool.ntp.org"
#define NTP_SERVER_2 "time.google.com"

// ---- Buffers / tasks ----
// PubSubClient's default buffer is 256 B, too small for the telemetry JSON.
// Must also hold the MQTT header (5 B + 2 B + topic length).
#define MQTT_BUFFER_SIZE       1024
#define TELEMETRY_QUEUE_DEPTH  3
#define MQTT_TASK_STACK        8192

// PubSubClient needs: 5 B fixed header + 2 B topic length + topic + payload.
#define TELEMETRY_MAX_PAYLOAD  (MQTT_BUFFER_SIZE - 7 - (sizeof(TOPIC_TELEMETRY) - 1))

// Print every built payload to Serial (default ON). Build with
// -D PRINT_PAYLOAD_TO_SERIAL=0 to silence it.
#ifndef PRINT_PAYLOAD_TO_SERIAL
#define PRINT_PAYLOAD_TO_SERIAL 1
#endif
