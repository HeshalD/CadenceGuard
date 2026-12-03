# Step 2: Isolation Forest on vibration features

Presumed-normal data only. No labels. A high alarm rate means 'different from
the training days', not 'faulty'.

- Features: 22
- Training messages: 7,839
- Seeds: [0, 1, 2, 3, 4] (scores averaged)
- Test alarm rate per seed at the 99.0th percentile threshold: 0.2% to 0.2%

## Alarm rates (main threshold)
Threshold = 99.0th percentile of tune scores = 0.7332

| Group | Messages | Alarm rate |
|---|---:|---:|
| train | 7,839 | 1.2% |
| tune | 2,743 | 1.0% |
| test | 6,111 | 0.2% |
| train, other | 6,301 | 1.4% |
| train, very low vibration | 1,538 | 0.0% |
| tune, other | 2,731 | 1.0% |
| tune, very low vibration | 12 | 0.0% |
| test, other | 2,150 | 0.7% |
| test, very low vibration | 3,961 | 0.0% |
| train, spiky | 1,074 | 7.9% |
| tune, spiky | 334 | 8.4% |
| test, spiky | 266 | 5.6% |

## Sensitivity to the threshold percentile

Threshold = 95.0th percentile of tune scores = 0.5990

| Group | Messages | Alarm rate |
|---|---:|---:|
| train | 7,839 | 4.9% |
| tune | 2,743 | 5.0% |
| test | 6,111 | 1.0% |
| train, other | 6,301 | 6.1% |
| train, very low vibration | 1,538 | 0.0% |
| tune, other | 2,731 | 5.1% |
| tune, very low vibration | 12 | 0.0% |
| test, other | 2,150 | 2.8% |
| test, very low vibration | 3,961 | 0.0% |
| train, spiky | 1,074 | 35.0% |
| tune, spiky | 334 | 41.3% |
| test, spiky | 266 | 22.6% |

Threshold = 99.9th percentile of tune scores = 0.8046

| Group | Messages | Alarm rate |
|---|---:|---:|
| train | 7,839 | 0.2% |
| tune | 2,743 | 0.1% |
| test | 6,111 | 0.0% |
| train, other | 6,301 | 0.3% |
| train, very low vibration | 1,538 | 0.0% |
| tune, other | 2,731 | 0.1% |
| tune, very low vibration | 12 | 0.0% |
| test, other | 2,150 | 0.1% |
| test, very low vibration | 3,961 | 0.0% |
| train, spiky | 1,074 | 1.3% |
| tune, spiky | 334 | 0.9% |
| test, spiky | 266 | 0.8% |

## Alarm rate per day (main threshold)

| Day | Split | Messages | Alarm rate | Very low vibration share |
|---|---|---:|---:|---:|
| 2026-11-05 | train | 128 | 2.3% | 2% |
| 2026-11-06 | train | 731 | 3.1% | 0% |
| 2026-11-07 | train | 571 | 3.0% | 13% |
| 2026-11-08 | train | 643 | 1.4% | 18% |
| 2026-11-09 | train | 553 | 1.8% | 59% |
| 2026-11-10 | train | 2,253 | 0.4% | 23% |
| 2026-11-11 | train | 1,331 | 0.2% | 8% |
| 2026-11-12 | train | 813 | 1.6% | 46% |
| 2026-11-13 | train | 736 | 0.5% | 0% |
| 2026-11-18 | train | 80 | 0.0% | 0% |
| 2026-11-19 | tune | 500 | 2.6% | 0% |
| 2026-11-20 | tune | 881 | 0.7% | 1% |
| 2026-11-21 | tune | 1,332 | 0.4% | 0% |
| 2026-11-22 | tune | 30 | 13.3% | 3% |
| 2026-11-24 | test | 1,195 | 0.1% | 0% |
| 2026-11-25 | test | 1,758 | 0.7% | 50% |
| 2026-11-26 | test | 2,478 | 0.0% | 98% |
| 2026-11-27 | test | 680 | 0.1% | 96% |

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
  "isolation_forest": "scikit-learn defaults",
  "features": [
    "std_min",
    "std_mid",
    "std_max",
    "skewness_min",
    "skewness_mid",
    "skewness_max",
    "kurtosis_min",
    "kurtosis_mid",
    "kurtosis_max",
    "band_low_energy_min",
    "band_low_energy_mid",
    "band_low_energy_max",
    "band_mid_energy_min",
    "band_mid_energy_mid",
    "band_mid_energy_max",
    "band_high_energy_min",
    "band_high_energy_mid",
    "band_high_energy_max",
    "total_std",
    "total_band_low",
    "total_band_mid",
    "total_band_high"
  ]
}
```
