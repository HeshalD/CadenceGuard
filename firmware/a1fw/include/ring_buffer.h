#pragma once
#include <Arduino.h>
#include <esp_heap_caps.h>

// Simple mutex-guarded circular buffer, allocated in PSRAM.
// One or more producers call push()/pushBlock(); one consumer calls
// popLatest() to pull the most recent N samples for inspection or
// (in later phases) for feature extraction.
template <typename T>
class RingBuffer {
public:
    bool begin(size_t capacity) {
        _capacity = capacity;
        _buf = (T*)heap_caps_malloc(capacity * sizeof(T), MALLOC_CAP_SPIRAM);
        if (!_buf) {
            // Fall back to internal RAM if PSRAM alloc fails — better to
            // run degraded than not at all, but this should be investigated
            // if it happens (PSRAM misconfigured, or buffer too large).
            _buf = (T*)heap_caps_malloc(capacity * sizeof(T), MALLOC_CAP_8BIT);
        }
        if (!_buf) return false;
        _mutex = xSemaphoreCreateMutex();
        _head = 0;
        _count = 0;
        return _mutex != nullptr;
    }

    // Push one sample. Called from acquisition tasks/callbacks.
    void push(T value) {
        if (xSemaphoreTake(_mutex, 0) != pdTRUE) {
            // Producer must not block waiting for a reader — if the lock
            // is held, count it as a dropped sample and move on.
            _droppedByLock++;
            return;
        }
        _buf[_head] = value;
        _head = (_head + 1) % _capacity;
        if (_count < _capacity) _count++;
        else _overwritten++;
        xSemaphoreGive(_mutex);
    }

    // Copy out the most recent `n` samples (oldest first) into dst.
    // Returns the number actually copied.
    size_t popLatest(T* dst, size_t n) {
        if (xSemaphoreTake(_mutex, pdMS_TO_TICKS(50)) != pdTRUE) return 0;
        size_t available = _count;
        size_t take = (n < available) ? n : available;
        size_t start = (_head + _capacity - take) % _capacity;
        for (size_t i = 0; i < take; i++) {
            dst[i] = _buf[(start + i) % _capacity];
        }
        xSemaphoreGive(_mutex);
        return take;
    }

    size_t count() { return _count; }
    uint32_t droppedByLock() { return _droppedByLock; }
    uint32_t overwritten() { return _overwritten; }

private:
    T* _buf = nullptr;
    size_t _capacity = 0;
    size_t _head = 0;
    size_t _count = 0;
    uint32_t _droppedByLock = 0;
    uint32_t _overwritten = 0;
    SemaphoreHandle_t _mutex = nullptr;
};
