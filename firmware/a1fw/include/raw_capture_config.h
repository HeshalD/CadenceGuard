#pragma once

// Add this alongside your existing mqtt_config.h constants (or append
// into that file directly — doesn't matter which, as long as it's
// included before raw_capture.h).

#define TOPIC_RAW "nwsdb/" SITE_ID "/" PUMP_ID "/" NODE_ID "/raw"

// How often a full capture (all channels) is taken and published.
#define CAPTURE_INTERVAL_MS   (5UL * 60UL * 1000UL)   // every 5 minutes

// Window length per channel, in seconds. Kept short deliberately —
// Phase 4 needs enough for one FFT/feature computation, not a long
// recording. Adjust once you see what real feature extraction needs.
#define CAPTURE_ACCEL_SECONDS    1.5f
#define CAPTURE_AE_SECONDS       1.0f
#define CAPTURE_CURRENT_SECONDS  1.5f
#define CAPTURE_MIC_SECONDS      1.0f

// Max payload bytes per MQTT message (header + data). Kept well under
// typical limits so this doesn't stress the ESP32's regular heap
// (PubSubClient's buffer lives in normal RAM, not PSRAM).
#define RAW_CHUNK_MAX_PAYLOAD_BYTES 4096
