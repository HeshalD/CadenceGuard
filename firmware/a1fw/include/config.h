#pragma once

// ---- Confirmed GPIO assignments (from soldered board) ----
#define PIN_I2C_SDA        8
#define PIN_I2C_SCL        9
#define PIN_ONEWIRE_TEMP   18
#define PIN_ADC_AE         1   // ADC1_CH0 — piezo AE sensor
#define PIN_ADC_CURRENT    2   // ADC1_CH1 — SCT-013
#define PIN_I2S_WS         15
#define PIN_I2S_SCK        16
#define PIN_I2S_SD         17
#define I2S_PORT           I2S_NUM_0

// ---- MPU6050 ----
#define MPU6050_ADDR       0x68
#define ACCEL_SAMPLE_RATE_HZ  1000
#define ACCEL_RING_CAPACITY   5000   // 5 seconds of headroom

// ---- Microphone (INMP441) ----
#define MIC_SAMPLE_RATE_HZ    16000
#define MIC_RING_CAPACITY     16000  // 1 second of headroom

// ---- AE piezo + current sensor (shared ADC1, timer-driven oneshot) ----
// This is a first-pass rate. It is NOT guaranteed to be hit exactly —
// the monitor task in Phase 1 tells you the real achieved rate.
// If the achieved rate falls well short of this target, lower it and
// re-test rather than fighting the timer.
// 20 kHz was tried and tripped the task watchdog: two adc_oneshot_read()
// calls per 50 us tick starve IDLE0 on core 0. 5 kHz leaves headroom; going
// higher needs the continuous (DMA) ADC driver.
#define AE_TARGET_SAMPLE_RATE_HZ       5000
#define CURRENT_TARGET_SAMPLE_RATE_HZ  5000   // sampled at same rate as AE,
                                               // then software-averaged down
                                               // to ~1 kHz effective (see main.cpp)
#define CURRENT_DECIMATION             5      // average every N raw samples

#define AE_RING_CAPACITY        10000   // 2 seconds at 5 kHz
#define CURRENT_RING_CAPACITY   2000    // 2 seconds at ~1 kHz effective

// ---- Temperature (DS18B20) ----
#define TEMP_READ_INTERVAL_MS   5000

// ---- Rate verification ----
#define MONITOR_REPORT_INTERVAL_MS  5000
