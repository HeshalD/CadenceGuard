#pragma once
#include <Wire.h>

// Register map (partial — only what FIFO-based accel sampling needs)
#define MPU_REG_SMPLRT_DIV   0x19
#define MPU_REG_CONFIG       0x1A
#define MPU_REG_ACCEL_CONFIG 0x1C
#define MPU_REG_FIFO_EN      0x23
#define MPU_REG_INT_ENABLE   0x38
#define MPU_REG_INT_STATUS   0x3A
#define MPU_REG_USER_CTRL    0x6A
#define MPU_REG_PWR_MGMT_1   0x6B
#define MPU_REG_PWR_MGMT_2   0x6C
#define MPU_REG_FIFO_COUNT_H 0x72
#define MPU_REG_FIFO_R_W     0x74
#define MPU_REG_WHO_AM_I     0x75

// One accel sample as pushed through the FIFO: raw 16-bit signed, per axis.
struct AccelSample {
    int16_t x, y, z;
};

class Mpu6050Fifo {
public:
    // accelFsSel: 0=±2g(16384 LSB/g) 1=±4g(8192) 2=±8g(4096) 3=±16g(2048)
    bool begin(uint8_t i2cAddr = 0x68, uint8_t accelFsSel = 2) {
        _addr = i2cAddr;
        _accelFsSel = accelFsSel;

        // Full device reset first (as Adafruit's driver does), so a part left
        // in an odd state by a bus glitch comes back to defaults.
        if (!writeReg(MPU_REG_PWR_MGMT_1, 0x80)) return false;   // DEVICE_RESET
        delay(100);
        // Wake and select the gyro-X PLL as clock (CLKSEL=1). The 8 MHz
        // internal oscillator is loose enough to run the sample rate ~10% fast.
        if (!writeReg(MPU_REG_PWR_MGMT_1, 0x01)) return false;
        delay(50);

        uint8_t who = 0;
        if (!readReg(MPU_REG_WHO_AM_I, who)) return false;
        if (who != 0x68 && who != 0x72 && who != 0x98) {
            // Unexpected WHO_AM_I — likely wrong address or wiring fault.
            // Not fatal here; caller should check begin()'s return value
            // AND print this value if init fails downstream.
            _lastWhoAmI = who;
        }

        // Gyros stay powered: the PLL clock above uses gyro X as its
        // reference, and a stopped reference would stall the clock. Their
        // data is never pushed into the FIFO (FIFO_EN below is accel only).
        writeReg(MPU_REG_PWR_MGMT_2, 0x00);

        // DLPF_CFG = 1 -> accel bandwidth 184 Hz, internal sample base 1kHz
        writeReg(MPU_REG_CONFIG, 0x01);

        // Accel full-scale range
        writeReg(MPU_REG_ACCEL_CONFIG, (accelFsSel & 0x03) << 3);

        // Sample rate divider: base rate is 1kHz when DLPF enabled.
        // Rate = 1000 / (1 + SMPLRT_DIV)
        writeReg(MPU_REG_SMPLRT_DIV, 0x00); // -> 1000 Hz

        // Only push accel X/Y/Z into the FIFO (6 bytes per sample)
        writeReg(MPU_REG_FIFO_EN, 0x08);

        // Reset then enable FIFO
        writeReg(MPU_REG_USER_CTRL, 0x04); // FIFO_RESET
        delay(5);
        writeReg(MPU_REG_USER_CTRL, 0x40); // FIFO_EN

        switch (accelFsSel) {
            case 0: _lsbPerG = 16384.0f; break;
            case 1: _lsbPerG = 8192.0f;  break;
            case 2: _lsbPerG = 4096.0f;  break;
            default: _lsbPerG = 2048.0f; break;
        }
        return true;
    }

    float lsbPerG() const { return _lsbPerG; }
    uint8_t lastWhoAmI() const { return _lastWhoAmI; }
    // True if the registers begin() set still hold their values. If a read
    // fails we can't tell, so report intact rather than reinit on a bus error.
    bool configIntact() {
        uint8_t cfg[4], ctrl[2], fifoEn;
        if (!readBlock(MPU_REG_SMPLRT_DIV, cfg, 4) ||
            !readBlock(MPU_REG_USER_CTRL, ctrl, 2) ||
            !readBlock(MPU_REG_FIFO_EN, &fifoEn, 1)) return true;
        return cfg[0] == 0x00 &&                         // SMPLRT_DIV
               cfg[1] == 0x01 &&                         // CONFIG (DLPF)
               cfg[3] == ((_accelFsSel & 0x03) << 3) &&  // ACCEL_CONFIG
               (ctrl[0] & 0x40) &&                       // USER_CTRL.FIFO_EN
               !(ctrl[1] & 0x40) &&                      // PWR_MGMT_1.SLEEP
               fifoEn == 0x08;                           // accel only
    }

    bool reinit() {
        _reinits++;
        return begin(_addr, _accelFsSel);
    }
    uint32_t reinits() const { return _reinits; }

    // Discard FIFO contents and restart on a 6-byte frame boundary.
    void realign() { resetFifo(); }

    // Failed read attempts (each retried), and reads that failed all retries.
    uint32_t i2cRetries() const { return _i2cRetries; }
    uint32_t i2cFailures() const { return _i2cFailures; }

    // Drain whatever is currently in the FIFO into dst (up to maxSamples).
    // Returns number of samples read. Sets overflowed=true if the FIFO
    // had hit its 1024-byte limit since the last drain (data was lost —
    // this means the FIFO isn't being drained often enough).
    size_t drain(AccelSample* dst, size_t maxSamples, bool& overflowed) {
        overflowed = false;
        uint16_t byteCount = readFifoCount();
        if (byteCount >= 1024) {
            // FIFO is full, so data was lost and the stream is no longer
            // aligned to 6-byte samples. Reset to realign.
            overflowed = true;
            resetFifo();
            return 0;
        }

        size_t sampleCount = byteCount / 6;
        if (sampleCount > maxSamples) sampleCount = maxSamples;

        // Wire's RX buffer is 128 bytes, so read in chunks of at most
        // 21 samples (126 bytes). Re-addressing FIFO_R_W each chunk is fine:
        // the register doesn't auto-increment, it pops the next FIFO byte.
        const size_t kChunkSamples = 21;
        size_t done = 0;
        while (done < sampleCount) {
            size_t chunk = sampleCount - done;
            if (chunk > kChunkSamples) chunk = kChunkSamples;
            size_t bytes = chunk * 6;

            uint8_t raw[kChunkSamples * 6];
            if (!readBlock(MPU_REG_FIFO_R_W, raw, bytes)) {
                // Still failing after retries: the byte stream may be
                // misaligned, so realign the FIFO.
                resetFifo();
                return done;
            }

            for (size_t i = 0; i < chunk; i++) {
                const uint8_t* b = raw + i * 6;
                dst[done + i].x = (int16_t)((b[0] << 8) | b[1]);
                dst[done + i].y = (int16_t)((b[2] << 8) | b[3]);
                dst[done + i].z = (int16_t)((b[4] << 8) | b[5]);
            }
            done += chunk;
        }
        return done;
    }

private:
    uint8_t _addr = 0x68;
    uint8_t _accelFsSel = 2;
    float _lsbPerG = 4096.0f;
    uint8_t _lastWhoAmI = 0;
    volatile uint32_t _i2cRetries = 0;
    volatile uint32_t _i2cFailures = 0;
    volatile uint32_t _reinits = 0;

    bool writeReg(uint8_t reg, uint8_t val) {
        Wire.beginTransmission(_addr);
        Wire.write(reg);
        Wire.write(val);
        return Wire.endTransmission() == 0;
    }

    bool readReg(uint8_t reg, uint8_t& val) {
        Wire.beginTransmission(_addr);
        Wire.write(reg);
        if (Wire.endTransmission(false) != 0) return false;
        if (Wire.requestFrom((int)_addr, 1) != 1) return false;
        val = Wire.read();
        return true;
    }

    void resetFifo() {
        writeReg(MPU_REG_USER_CTRL, 0x44); // FIFO_RESET (self-clearing) + FIFO_EN
    }

    uint16_t readFifoCount() {
        uint8_t b[2];
        if (!readBlock(MPU_REG_FIFO_COUNT_H, b, 2)) return 0;
        return ((uint16_t)b[0] << 8) | b[1];
    }

    // Write-then-read with retries. The NACKs seen on this bus are transient
    // and land in the address phase, before any FIFO byte is popped, so an
    // immediate retry is safe.
    bool readBlock(uint8_t reg, uint8_t* dst, size_t n) {
        for (int attempt = 0; attempt < 3; attempt++) {
            Wire.beginTransmission(_addr);
            Wire.write(reg);
            if (Wire.endTransmission(false) == 0 &&
                Wire.requestFrom((int)_addr, (int)n, (int)true) == n) {
                for (size_t i = 0; i < n; i++) dst[i] = Wire.read();
                return true;
            }
            while (Wire.available()) Wire.read();
            _i2cRetries++;
        }
        _i2cFailures++;
        return false;
    }
};
