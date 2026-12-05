# Step 4c: LIME explanations of Isolation Forest alarms

LIME explains the model's score. It does not say what is wrong with the pump.

## Environment
- Platform: Linux-6.18.44-fc-v1252-x86_64-with-glibc2.39
- Python 3.13.18, numpy 2.5.3, scikit-learn 1.9.1, lime 0.2.0.1
- Isolation Forest threshold (99th percentile of tune scores): 0.7332
- Alarms explained: train 91, tune 28, test 15 (total 134)

## 1. Reasons named most often (top 3 features by positive weight)

| Feature | Alarms naming it (all splits) | Share | Test alarms naming it |
|---|---:|---:|---:|
| band_high_energy_min | 134 | 100% | 15 |
| band_high_energy_max | 134 | 100% | 15 |
| band_high_energy_mid | 107 | 80% | 13 |
| total_band_high | 27 | 20% | 2 |

Alarms with fewer than 3 positive weights: 0
Alarms whose three reasons are exactly band_high_energy min, mid and max (a fixed answer that ignores the window): 80%

## 2. Fidelity: R squared of LIME's local linear model

| Statistic | Value |
|---|---:|
| Median | 0.79 |
| 10th percentile | 0.78 |
| 90th percentile | 0.80 |
| Alarms with R squared below 0.5 | 0% |

Time to explain one alarm on this computer: median 0.15 s, maximum 0.22 s.

## 3. Stability: same window, 10 different LIME seeds

(40 alarms drawn with a fixed seed)

| Statistic | Value |
|---|---:|
| Mean overlap of the reason sets (Jaccard), median over windows | 0.73 |
| Same top reason in at least 8 of 10 seeds | 25% of windows |
| Same top reason in all 10 seeds | 0% of windows |

## 4. Known cause: exact amplitude scaling of test windows outside the very low state

Changed features: std (4) and band energy (12) = 16 of 22. Unchanged: skewness and kurtosis (6).
Chance level by arithmetic: all three reasons among the changed features 36.4%; top reason among the changed features 72.7%.
Only windows that alarm after scaling and did not alarm before are explained.

| k | Newly alarming windows | All 3 reasons are changed features | Top reason is a changed feature |
|---:|---:|---:|---:|
| 3 | 42 | 100% (42) | 100% (42) |
| 10 | 60 | 100% (60) | 100% (60) |

## 5. Agreement with occlusion (replace one feature by its training median)

| Statistic | Value | Chance level |
|---|---:|---:|
| Mean overlap of the top 3 reasons | 25% | 14% |
| Same top reason | 18% | 5% |

## Test alarms in words

Percentile = where the window's value falls among the training windows (100% = the largest).

| Time (UTC+05:30) | Score | Reasons (feature = value, training percentile) |
|---|---:|---|
| 2026-11-24 23:44 | 0.770 | band_high_energy_min = 1875 (98%); band_high_energy_max = 2.409e+04 (98%); band_high_energy_mid = 1.924e+04 (99%) |
| 2026-11-25 04:29 | 0.762 | band_high_energy_min = 3.668e+04 (100%); band_high_energy_max = 4.485e+04 (99%); band_high_energy_mid = 4.213e+04 (100%) |
| 2026-11-25 07:14 | 0.756 | band_high_energy_min = 6681 (99%); band_high_energy_max = 1.909e+04 (98%); total_band_high = 4.47e+04 (98%) |
| 2026-11-25 08:35 | 0.779 | band_high_energy_min = 1.379e+04 (99%); band_high_energy_max = 5.924e+04 (100%); band_high_energy_mid = 3.699e+04 (100%) |
| 2026-11-25 08:59 | 0.757 | band_high_energy_max = 3.913e+04 (99%); band_high_energy_min = 2.396e+04 (100%); band_high_energy_mid = 2.947e+04 (99%) |
| 2026-11-25 09:07 | 0.738 | band_high_energy_min = 6959 (99%); band_high_energy_max = 4.231e+04 (99%); band_high_energy_mid = 2.105e+04 (99%) |
| 2026-11-25 10:20 | 0.739 | band_high_energy_max = 3.284e+04 (99%); band_high_energy_min = 1269 (97%); band_high_energy_mid = 1.451e+04 (98%) |
| 2026-11-25 10:45 | 0.811 | band_high_energy_max = 5.056e+04 (99%); band_high_energy_min = 2.624e+04 (100%); band_high_energy_mid = 4.185e+04 (100%) |
| 2026-11-25 12:54 | 0.749 | band_high_energy_min = 3600 (99%); band_high_energy_max = 2.443e+04 (98%); band_high_energy_mid = 1.7e+04 (98%) |
| 2026-11-25 13:31 | 0.775 | band_high_energy_min = 1.916e+04 (100%); band_high_energy_max = 3.479e+04 (99%); band_high_energy_mid = 3.354e+04 (100%) |
| 2026-11-25 15:47 | 0.772 | band_high_energy_min = 2.118e+04 (100%); band_high_energy_max = 3.466e+04 (99%); band_high_energy_mid = 2.281e+04 (99%) |
| 2026-11-25 16:11 | 0.772 | band_high_energy_min = 1.169e+04 (99%); band_high_energy_max = 3.314e+04 (99%); band_high_energy_mid = 1.857e+04 (98%) |
| 2026-11-25 16:33 | 0.809 | band_high_energy_min = 2.352e+04 (100%); band_high_energy_max = 6.464e+04 (100%); band_high_energy_mid = 2.776e+04 (99%) |
| 2026-11-25 17:05 | 0.749 | band_high_energy_min = 3915 (99%); band_high_energy_max = 1.63e+04 (97%); band_high_energy_mid = 5556 (97%) |
| 2026-11-27 02:19 | 0.790 | band_high_energy_min = 4.196e+04 (100%); band_high_energy_max = 5.321e+04 (99%); total_band_high = 1.384e+05 (100%) |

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
  "lime_samples": 5000,
  "n_reasons": 3,
  "stability_windows": 40,
  "stability_seeds": [
    0,
    1,
    2,
    3,
    4,
    5,
    6,
    7,
    8,
    9
  ],
  "known_cause_scales": [
    3.0,
    10.0
  ],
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
