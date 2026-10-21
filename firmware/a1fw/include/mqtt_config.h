#pragma once

// ---- Gateway (from the Pi handoff doc) ----
#define MQTT_BROKER_IP   "192.168.8.50"
#define MQTT_BROKER_PORT 1883

// ---- Site / node identity ----
#define SITE_ID    "badulla"

// IMPORTANT: stays "test" until Phase 4 produces real calibrated features.
// Publishing as "pump01" before then would write placeholder/incomplete
// data into the bucket your real healthy-baseline training data comes from.
#define PUMP_ID    "test"
#define NODE_ID    "a1"

#define MQTT_CLIENT_ID "a1_" PUMP_ID   // must be fixed/unique on the broker

// ---- Topics (built from the tree in the handoff doc) ----
#define TOPIC_TELEMETRY "nwsdb/" SITE_ID "/" PUMP_ID "/" NODE_ID "/telemetry"
#define TOPIC_STATUS    "nwsdb/" SITE_ID "/" PUMP_ID "/" NODE_ID "/status"

// ---- Timing ----
#define HEARTBEAT_INTERVAL_MS  30000   // matches the interval suggested
                                        // for A1/A2 alignment in the handoff

// ---- NTP ----
// Primary: public pool (the Pi's internet-connected Wi-Fi router has
// outbound access). Fall back to the Pi itself once chrony is actually
// set up there (currently unverified in the handoff doc) — swap this
// if/when that's confirmed working.
#define NTP_SERVER_1 "pool.ntp.org"
#define NTP_SERVER_2 "time.google.com"
