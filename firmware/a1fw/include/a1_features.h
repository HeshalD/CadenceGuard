#pragma once
// CadenceGuard A1 — Phase 4 feature extraction engine.
//
// This is the same math that was validated against the Python reference
// (export_and_reference.py) on real captures for all six channels — just
// refactored to return values in structs instead of printing them.
// Do NOT "tidy up" the numerics here without re-running the parity test:
// the order of operations (mean-remove -> Hann over the ORIGINAL n ->
// zero-pad to next power of two -> FFT) is what makes Python and C
// compute the literal same thing.
//
// No Arduino/FreeRTOS dependency, so it also compiles on a PC for the
// host_test/ check.

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <algorithm>

#ifdef ARDUINO
#include <esp_heap_caps.h>
#endif

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

namespace feat {

// Big buffers go to PSRAM on the ESP32 (falls back to normal RAM), plain
// malloc on a PC.
inline void* allocBig(size_t bytes) {
#ifdef ARDUINO
    void* p = heap_caps_malloc(bytes, MALLOC_CAP_SPIRAM);
    if (!p) p = heap_caps_malloc(bytes, MALLOC_CAP_8BIT);
    return p;
#else
    return malloc(bytes);
#endif
}

inline size_t nextPow2(size_t n) {
    size_t p = 1;
    while (p < n) p *= 2;
    return p;
}

struct AccelFeatures {
    double mean, variance, std, skewness, kurtosis;
    double rms, rss, ss;
    double shape_factor, impulse_factor, crest_factor;
    double band_low_energy, band_mid_energy, band_high_energy;
};

struct AeFeatures {
    double cps;
    double threshold_used;   // PLACEHOLDER: 95th percentile of the window itself
    double band_low, band_mid, band_high;   // fractions of total energy
};

struct MicFeatures {
    double band_low, band_mid, band_high;   // fractions of total energy
    double spectral_centroid_hz;
};

struct CurrentFeatures {
    double rms_raw, mean_raw;   // raw ADC counts, NOT amps (uncalibrated)
};

class Engine {
public:
    // maxSamples: longest window of any channel.
    // maxFft:     largest power-of-two FFT size needed.
    bool begin(size_t maxSamples, size_t maxFft) {
        _maxFft = maxFft;
        _maxSamples = maxSamples;
        _fftBuf  = (float*)allocBig(maxFft * 2 * sizeof(float));
        _magBuf  = (float*)allocBig((maxFft / 2 + 1) * sizeof(float));
        _sortBuf = (float*)allocBig(maxSamples * sizeof(float));
        return _fftBuf && _magBuf && _sortBuf;
    }

    // 11 statistical features + 3 raw band energies.
    bool computeAccel(const float* x, size_t n, float fs, AccelFeatures& out) {
        double sum = 0, sumSq = 0, sumAbs = 0;
        float peak = 0;
        for (size_t i = 0; i < n; i++) {
            sum += x[i];
            sumSq += (double)x[i] * x[i];
            sumAbs += fabsf(x[i]);
            if (fabsf(x[i]) > peak) peak = fabsf(x[i]);
        }
        double mean = sum / n;
        double variance = 0;
        for (size_t i = 0; i < n; i++) {
            double d = x[i] - mean;
            variance += d * d;
        }
        variance /= n;   // population variance, matches np.var default
        double sd = sqrt(variance);
        double rms = sqrt(sumSq / n);
        double meanAbs = sumAbs / n;

        double skew = 0, kurt = 0;
        if (sd > 0) {
            for (size_t i = 0; i < n; i++) {
                double z = (x[i] - mean) / sd;
                skew += z * z * z;
                kurt += z * z * z * z;
            }
            skew /= n;
            kurt = (kurt / n) - 3.0;   // excess kurtosis
        }

        out.mean = mean;
        out.variance = variance;
        out.std = sd;
        out.skewness = skew;
        out.kurtosis = kurt;
        out.rms = rms;
        out.rss = sqrt(sumSq);
        out.ss = sumSq;
        out.shape_factor   = (meanAbs > 0) ? rms / meanAbs : 0;
        out.impulse_factor = (meanAbs > 0) ? peak / meanAbs : 0;
        out.crest_factor   = (rms > 0) ? peak / rms : 0;

        int nFft = spectrum(x, n);
        if (nFft < 0) return false;
        bands(nFft, fs, &out.band_low_energy, &out.band_mid_energy, &out.band_high_energy);
        return true;
    }

    // counts-per-second above a 95th-percentile threshold + normalized bands.
    bool computeAe(const float* x, size_t n, float fs, AeFeatures& out) {
        if (n > _maxSamples) return false;
        for (size_t i = 0; i < n; i++) _sortBuf[i] = x[i];
        std::sort(_sortBuf, _sortBuf + n);
        // 95th percentile, linear interpolation: numpy's default method.
        double idx = 0.95 * (n - 1);
        size_t lo = (size_t)floor(idx);
        size_t hi = (size_t)ceil(idx);
        double frac = idx - lo;
        double threshold = _sortBuf[lo] + ((double)_sortBuf[hi] - _sortBuf[lo]) * frac;

        size_t crossings = 0;
        for (size_t i = 0; i < n; i++) if ((double)x[i] > threshold) crossings++;
        double durationS = (double)n / fs;

        int nFft = spectrum(x, n);
        if (nFft < 0) return false;
        double low, mid, high;
        bands(nFft, fs, &low, &mid, &high);
        double total = totalEnergy(nFft);
        if (total == 0) total = 1.0;

        out.cps = (durationS > 0) ? crossings / durationS : 0.0;
        out.threshold_used = threshold;
        out.band_low = low / total;
        out.band_mid = mid / total;
        out.band_high = high / total;
        return true;
    }

    // normalized bands + spectral centroid.
    bool computeMic(const float* x, size_t n, float fs, MicFeatures& out) {
        int nFft = spectrum(x, n);
        if (nFft < 0) return false;
        double low, mid, high;
        bands(nFft, fs, &low, &mid, &high);
        double total = totalEnergy(nFft);
        if (total == 0) total = 1.0;

        double sumFreqMag = 0, sumMag = 0;
        for (int k = 0; k <= nFft / 2; k++) {
            double freq = (double)k * fs / nFft;
            sumFreqMag += freq * _magBuf[k];
            sumMag += _magBuf[k];
        }
        out.band_low = low / total;
        out.band_mid = mid / total;
        out.band_high = high / total;
        out.spectral_centroid_hz = (sumMag > 0) ? sumFreqMag / sumMag : 0.0;
        return true;
    }

    // raw-count RMS and mean, no FFT.
    static void computeCurrent(const float* x, size_t n, CurrentFeatures& out) {
        double sum = 0, sumSq = 0;
        for (size_t i = 0; i < n; i++) {
            sum += x[i];
            sumSq += (double)x[i] * x[i];
        }
        out.rms_raw = sqrt(sumSq / n);
        out.mean_raw = sum / n;
    }

private:
    float* _fftBuf = nullptr;    // interleaved re, im
    float* _magBuf = nullptr;    // |X[k]|, k = 0..nFft/2
    float* _sortBuf = nullptr;
    size_t _maxFft = 0, _maxSamples = 0;

    // In-place radix-2 complex FFT (decimation-in-time) on interleaved
    // [re0, im0, re1, im1, ...], length n (power of two). Twiddles are
    // computed in double, applied in float.
    static void fftRadix2(float* buf, size_t n) {
        for (size_t i = 1, j = 0; i < n; i++) {
            size_t bit = n >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) {
                std::swap(buf[2 * i], buf[2 * j]);
                std::swap(buf[2 * i + 1], buf[2 * j + 1]);
            }
        }
        for (size_t len = 2; len <= n; len <<= 1) {
            double ang = -2.0 * M_PI / len;
            float wr = (float)cos(ang);
            float wi = (float)sin(ang);
            for (size_t i = 0; i < n; i += len) {
                float curWr = 1.0f, curWi = 0.0f;
                for (size_t k = 0; k < len / 2; k++) {
                    size_t a = i + k;
                    size_t b = i + k + len / 2;
                    float ur = buf[2 * a],     ui = buf[2 * a + 1];
                    float vr = buf[2 * b] * curWr - buf[2 * b + 1] * curWi;
                    float vi = buf[2 * b] * curWi + buf[2 * b + 1] * curWr;
                    buf[2 * a]     = ur + vr;
                    buf[2 * a + 1] = ui + vi;
                    buf[2 * b]     = ur - vr;
                    buf[2 * b + 1] = ui - vi;
                    float nextWr = curWr * wr - curWi * wi;
                    float nextWi = curWr * wi + curWi * wr;
                    curWr = nextWr;
                    curWi = nextWi;
                }
            }
        }
    }

    // Mean-remove, Hann-window over the ORIGINAL n, zero-pad to next pow2,
    // FFT. Fills _magBuf[0..nFft/2]. Returns nFft, or -1 if it won't fit.
    int spectrum(const float* x, size_t n) {
        size_t nFft = nextPow2(n);
        if (nFft > _maxFft || n < 2) return -1;

        double mean = 0;
        for (size_t i = 0; i < n; i++) mean += x[i];
        mean /= n;

        for (size_t i = 0; i < nFft; i++) {
            if (i < n) {
                float hann = 0.5f * (1.0f - cosf(2.0f * (float)M_PI * i / (n - 1)));
                _fftBuf[2 * i]     = ((float)(x[i] - mean)) * hann;
                _fftBuf[2 * i + 1] = 0.0f;
            } else {
                _fftBuf[2 * i]     = 0.0f;
                _fftBuf[2 * i + 1] = 0.0f;
            }
        }
        fftRadix2(_fftBuf, nFft);
        for (size_t k = 0; k <= nFft / 2; k++) {
            float re = _fftBuf[2 * k];
            float im = _fftBuf[2 * k + 1];
            _magBuf[k] = (float)sqrt((double)re * re + (double)im * im);
        }
        return (int)nFft;
    }

    // Raw energy in three equal thirds of 0..Nyquist.
    void bands(int nFft, float fs, double* low, double* mid, double* high) {
        float nyquist = fs / 2.0f;
        *low = *mid = *high = 0;
        for (int k = 0; k <= nFft / 2; k++) {
            double freq = (double)k * fs / nFft;
            double energy = (double)_magBuf[k] * _magBuf[k];
            if (freq < nyquist / 3.0) *low += energy;
            else if (freq < 2.0 * nyquist / 3.0) *mid += energy;
            else if (freq < nyquist) *high += energy;
        }
    }

    double totalEnergy(int nFft) {
        double total = 0;
        for (int k = 0; k <= nFft / 2; k++) total += (double)_magBuf[k] * _magBuf[k];
        return total;
    }
};

}  // namespace feat
