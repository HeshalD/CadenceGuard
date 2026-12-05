# Step 2b: operating regimes and regime-specific baselines

Regimes describe the sensor readings. They are NOT pump states (no pump log exists).

## Regime limits (largest axis std, g)
- Messages used, TRAINING DAYS ONLY (main period, not missing, not repeats): 19,667 of 32,656
- Valleys of the density of log10(largest std), Scott bandwidth: 0.0059, 0.0098, 0.0360, 0.2661, 1.4178
- Limits used (first 3 valleys): 0.0059 g, 0.0098 g, 0.0360 g
- R0: below limit 1 (noise-floor group). Then one regime per gap between limits. R3: above the last limit (loud group).
- Reference, first version (valleys from ALL main-period messages, test days included): 0.0060, 0.0340, 1.5428

Sensitivity of the first valleys to the bandwidth, training days only (decades of log10 std):

| Bandwidth | Valley 1 (g) | Valley 2 (g) | Valley 3 (g) |
|---|---:|---:|---:|
| Scott's rule (used) | 0.0059 | 0.0098 | 0.0360 |
| 0.05 | 0.0052 | 0.0104 | 0.0306 |
| 0.08 | 0.0054 | 0.0106 | 0.0335 |
| 0.12 | 0.0061 | 0.0368 | 0.2607 |

## Independent check with the microphone (not used by any model)
- Microphone centroid split (Otsu): 1220 Hz

| Regime | Messages | Share with a low microphone centroid |
|---|---:|---:|
| R0 | 5,534 | 97.5% |
| R1 | 2,368 | 0.8% |
| R2 | 3,988 | 1.1% |
| R3 | 20,766 | 23.2% |

## Passed messages by regime and split

| Regime | Train | Tune | Test | Baseline model? |
|---|---:|---:|---:|---|
| R0 | 1,542 | 12 | 3,966 | no, fewer than 1,000 in tune or test |
| R1 | 674 | 950 | 672 | no, fewer than 1,000 in tune or test |
| R2 | 1,261 | 1,443 | 1,240 | yes |
| R3 | 4,362 | 338 | 233 | no, fewer than 1,000 in tune or test |

## Regime changes between consecutive messages
- Pairs of consecutive messages (gap up to 35 s): 32,650
- Pairs with a different regime: 7,126 (21.83%)

## Largest axis std of passed messages by regime and split (median, g)

| Regime | Train | Tune | Test |
|---|---:|---:|---:|
| R0 | 0.0035 | 0.0036 | 0.0035 |
| R1 | 0.0076 | 0.0087 | 0.0083 |
| R2 | 0.0160 | 0.0119 | 0.0121 |
| R3 | 0.1438 | 0.2153 | 0.1707 |

## Baseline for regime R2
- Training messages: 1,261
- Threshold (99th percentile of R2 tune scores): 0.5179

| Group | Messages | Alarm rate |
|---|---:|---:|
| train | 1,261 | 4.60% |
| tune | 1,443 | 1.04% |
| test | 1,240 | 2.74% |

### R2 alarm rate per day (days with at least 50 messages)

| Day | Split | Messages | Alarm rate |
|---|---|---:|---:|
| 2026-11-06 | train | 237 | 5.9% |
| 2026-11-07 | train | 134 | 6.0% |
| 2026-11-08 | train | 132 | 6.1% |
| 2026-11-11 | train | 104 | 3.8% |
| 2026-11-13 | train | 588 | 0.0% |
| 2026-11-19 | tune | 134 | 6.0% |
| 2026-11-20 | tune | 443 | 0.5% |
| 2026-11-21 | tune | 862 | 0.6% |
| 2026-11-24 | test | 490 | 2.0% |
| 2026-11-25 | test | 739 | 1.8% |

### Response to amplitude scaling k (R2 test messages, n = 1,240)

| k | Baseline alarms | Left regime R2 (above its upper limit) |
|---:|---:|---:|
| 1.0 | 2.7% | 0.0% |
| 1.25 | 2.7% | 1.5% |
| 1.5 | 9.0% | 1.9% |
| 2.0 | 100.0% | 2.6% |
| 3.0 | 100.0% | 53.2% |
| 5.0 | 100.0% | 100.0% |
| 10.0 | 100.0% | 100.0% |

### For comparison: step 2 model (all regimes) on the same R2 test messages

| k | Alarms |
|---:|---:|
| 1.0 | 0.0% |
| 1.25 | 0.0% |
| 1.5 | 0.0% |
| 2.0 | 0.0% |
| 3.0 | 0.0% |
| 5.0 | 0.0% |
| 10.0 | 0.0% |

## Settings
```json
{
  "seeds": [
    0,
    1,
    2,
    3,
    4
  ],
  "threshold_percentile": 99.0,
  "min_messages_tune_and_test": 1000,
  "scales": [
    1.0,
    1.25,
    1.5,
    2.0,
    3.0,
    5.0,
    10.0
  ],
  "regime_limits_g": [
    0.005860326594133646,
    0.00976012727955937,
    0.03602314735099191
  ],
  "n_limits": 3,
  "limits_from": "training days only",
  "mic_threshold_hz": 1220.0
}
```
