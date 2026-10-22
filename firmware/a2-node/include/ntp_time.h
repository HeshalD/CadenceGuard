#pragma once
#include <Arduino.h>
#include <time.h>
#include <sys/time.h>

// The ESP32 has no RTC: after boot time() is near 1970 until NTP syncs.

inline void ntpTimeBegin(const char* server1, const char* server2) {
    configTime(0, 0, server1, server2);   // UTC, no DST: the 'ts' field is UTC
}

// True once the clock holds something plausible (after Nov 2023).
inline bool ntpTimeIsSynced() {
    return time(nullptr) > 1700000000;
}

// Writes "2026-10-18T15:30:30.000Z" into out (needs at least 25 bytes).
// Check ntpTimeIsSynced() first: never publish a 1970 timestamp.
inline void ntpGetIso8601Utc(char* out, size_t outSize) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    struct tm t;
    gmtime_r(&tv.tv_sec, &t);
    snprintf(out, outSize, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
             t.tm_year + 1900, t.tm_mon + 1, t.tm_mday,
             t.tm_hour, t.tm_min, t.tm_sec, (int)(tv.tv_usec / 1000));
}
