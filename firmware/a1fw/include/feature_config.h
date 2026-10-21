#pragma once
// Include AFTER config.h (uses its sample-rate macros).

// How often features are recomputed. Matches HEARTBEAT_INTERVAL_MS so each
// telemetry message carries a fresh set.
#ifndef FEATURE_INTERVAL_MS
#define FEATURE_INTERVAL_MS       30000
#endif

// Wait after boot so the ring buffers hold a full window before the first
// computation (the longest window is 1.5 s, so this is generous).
#ifndef FEATURE_STARTUP_DELAY_MS
#define FEATURE_STARTUP_DELAY_MS  10000
#endif

// Window length per channel. These are the SAME windows used for the raw
// captures the C/Python parity test was run on (1500 @ 1 kHz accel,
// 5000 @ 5 kHz AE, 1500 @ 1 kHz current, 16000 @ 16 kHz mic) — keep them
// equal to CAPTURE_*_SECONDS unless you re-run the parity test.
#ifndef FEATURE_ACCEL_SECONDS
#define FEATURE_ACCEL_SECONDS     1.5f
#endif
#ifndef FEATURE_AE_SECONDS
#define FEATURE_AE_SECONDS        1.0f
#endif
#ifndef FEATURE_CURRENT_SECONDS
#define FEATURE_CURRENT_SECONDS   1.5f
#endif
#ifndef FEATURE_MIC_SECONDS
#define FEATURE_MIC_SECONDS       1.0f
#endif

#ifndef FEATURE_CURRENT_RATE_HZ
#define FEATURE_CURRENT_RATE_HZ   (AE_TARGET_SAMPLE_RATE_HZ / CURRENT_DECIMATION)
#endif
