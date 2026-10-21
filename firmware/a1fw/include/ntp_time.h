#pragma once
#include <Arduino.h>
#include <time.h>
#include <sys/time.h>

// The ESP32 has no real-time clock of its own — on boot it has no idea
// what the actual date/time is. This asks an NTP server once WiFi is up,
// and the system clock then keeps reasonably accurate time between syncs.

inline void ntpTimeBegin(const char* server1, const char* server2) {
    configTime(0, 0, server1, server2); // 0,0 = UTC, no DST offset — we
                                         // want UTC for the 'ts' field
}

// Returns true once the clock has synced to something plausible (after
// boot, time() returns a small number near 1970 until NTP succeeds).
inline bool ntpTimeIsSynced() {
    time_t now = time(nullptr);
    return now > 1700000000; // roughly Nov 2023 — anything before this
                              // means NTP hasn't synced yet
}

// Writes "2026-10-06T09:15:02.120Z" into out (needs at least 25 bytes).
// Caller should check ntpTimeIsSynced() first — if not synced yet, this
// will produce a 1970-ish timestamp, which Telegraf will likely still
// parse but which is obviously wrong, so don't publish until synced.
inline void ntpGetIso8601Utc(char* out, size_t outSize) {
    struct timeval tv;
    gettimeofday(&tv, NULL);
    struct tm tmStruct;
    gmtime_r(&tv.tv_sec, &tmStruct);
    int ms = tv.tv_usec / 1000;
    snprintf(out, outSize, "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
              tmStruct.tm_year + 1900, tmStruct.tm_mon + 1, tmStruct.tm_mday,
              tmStruct.tm_hour, tmStruct.tm_min, tmStruct.tm_sec, ms);
}
