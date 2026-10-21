#pragma once
#include <Arduino.h>
#include "mqtt_transport.h"
#include "ntp_time.h"
#include "raw_capture_config.h"

// Channel IDs — the Pi-side script must use this same mapping.
#define CH_ACCEL_X   0   // float32, g
#define CH_ACCEL_Y   1   // float32, g
#define CH_ACCEL_Z   2   // float32, g
#define CH_AE        3   // uint16, raw ADC counts
#define CH_CURRENT   4   // float32, averaged raw ADC counts
#define CH_MIC       5   // int16, raw I2S samples

// Every chunk starts with this header. Packed, little-endian (native
// to the ESP32), 21 bytes. The Pi script parses with struct.unpack('<IIBHHII', ...).
struct __attribute__((packed)) RawFrameHeader {
    uint32_t capture_id;      // increments once per capture cycle (all channels share it)
    uint32_t capture_unix_s;  // UTC seconds at capture time, from NTP
    uint8_t  channel_id;
    uint16_t chunk_index;     // 0-based
    uint16_t chunk_count;     // total chunks for this channel in this capture
    uint32_t sample_rate_hz;
    uint32_t sample_count;    // samples in THIS chunk only
};

// Splits `data` (totalSamples of bytesPerSample each) into chunks under
// RAW_CHUNK_MAX_PAYLOAD_BYTES and publishes each as one MQTT message.
// Returns the number of chunks successfully published.
inline int publishChannelCapture(MqttTransport& transport,
                                  uint32_t captureId, uint32_t captureUnixS,
                                  uint8_t channelId, uint32_t sampleRateHz,
                                  const uint8_t* data, size_t totalSamples,
                                  size_t bytesPerSample) {
    if (totalSamples == 0) return 0;

    size_t maxSamplesPerChunk =
        (RAW_CHUNK_MAX_PAYLOAD_BYTES - sizeof(RawFrameHeader)) / bytesPerSample;
    if (maxSamplesPerChunk < 1) maxSamplesPerChunk = 1;

    uint16_t chunkCount = (uint16_t)((totalSamples + maxSamplesPerChunk - 1) / maxSamplesPerChunk);

    static uint8_t frameBuf[RAW_CHUNK_MAX_PAYLOAD_BYTES];
    int published = 0;

    for (uint16_t i = 0; i < chunkCount; i++) {
        size_t offset = (size_t)i * maxSamplesPerChunk;
        size_t thisCount = totalSamples - offset;
        if (thisCount > maxSamplesPerChunk) thisCount = maxSamplesPerChunk;

        RawFrameHeader hdr;
        hdr.capture_id = captureId;
        hdr.capture_unix_s = captureUnixS;
        hdr.channel_id = channelId;
        hdr.chunk_index = i;
        hdr.chunk_count = chunkCount;
        hdr.sample_rate_hz = sampleRateHz;
        hdr.sample_count = (uint32_t)thisCount;

        size_t dataBytes = thisCount * bytesPerSample;
        memcpy(frameBuf, &hdr, sizeof(hdr));
        memcpy(frameBuf + sizeof(hdr), data + offset * bytesPerSample, dataBytes);

        bool ok = transport.publishRaw(TOPIC_RAW, frameBuf, sizeof(hdr) + dataBytes);
        if (ok) published++;
        else {
            Serial.printf("[RAW] chunk publish failed (ch=%u idx=%u) — WiFi/MQTT hiccup, "
                          "this chunk is lost (no store-and-forward yet)\n", channelId, i);
        }
        vTaskDelay(pdMS_TO_TICKS(20)); // small gap so PubSubClient can
                                        // service acks between publishes
    }
    return published;
}
