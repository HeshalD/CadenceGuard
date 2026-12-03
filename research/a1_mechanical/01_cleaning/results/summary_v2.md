# Step 1b: cleaning summary, rules v2 (changes 1 to 5)

- All messages: 42,964
- Main period (from 2026-11-02 00:00:00 local): 42,897
- Earlier messages, kept but not used: 67

All figures below are for the main period.
One message can fail several checks, so rows do not add up to the totals.

## Temperature: reject checks (temperature is not a model input in v2)
| Check | Messages | Share |
|---|---:|---:|
| Missing | 2,176 | 5.1% |
| Sensor limit or power-on value | 11 | 0.0% |
| Outside plausible range | 4,859 | 11.3% |
| Jump from previous readings | 2,412 | 5.6% |

## Vibration: reject checks
| Check | Messages | Share |
|---|---:|---:|
| Missing | 429 | 1.0% |
| Repeat of an earlier message (first copy kept) | 9,812 | 22.9% |
| Gravity outside range calculated from training data | 25,886 | 60.3% |

## Vibration: review only (not rejected on this alone)
| Check | Messages | Share |
|---|---:|---:|
| Spiky window (kurtosis above review level) | 15,461 | 36.0% |
| Very low vibration | 5,788 | 13.5% |
| Very high vibration | 8,798 | 20.5% |

## Passed the checks
- Vibration: 15,268 (35.6%)
- Temperature: 33,450 (78.0%)
- Both: 10,741 (25.0%)
- Passed vibration AND flagged spiky: 1,726
- Passed vibration AND very high vibration: 30
- Passed vibration AND very low vibration: 3,860

Passing does not prove a reading is correct. It means these checks found no problem.

## Gravity range (calculated from the training period only)
- Accepted range: 0.8284 to 0.8366 g
- Reference messages used: 3,694

## Train, tune and test split (whole local days, in time order)
| Split | Days | Messages | Passed vibration | Passed share | Median gravity, quiet messages (g) |
|---|---:|---:|---:|---:|---:|
| train (2026-11-02 to 2026-11-18) | 13 | 27,235 | 7,890 | 29.0% | 0.8321 |
| tune (2026-11-19 to 2026-11-22) | 4 | 7,371 | 2,721 | 36.9% | 0.8337 |
| test (2026-11-23 to 2026-11-27) | 5 | 8,291 | 4,657 | 56.2% | 0.8362 |

## Sensitivity of the gravity range to its two chosen settings
Counts messages that are not missing and not repeats and have gravity inside the range.
| Quiet cut-off (g) | Percentiles | Range (g) | Passed vibration |
|---:|---|---|---:|
| 0.02 | 0.1 to 99.9 | 0.8282 to 0.8372 | 16,916 |
| 0.02 | 0.5 to 99.5 | 0.8289 to 0.8366 | 15,178 |
| 0.02 | 2.5 to 97.5 | 0.8297 to 0.8354 | 10,861 |
| 0.05 | 0.1 to 99.9 | 0.8277 to 0.8372 | 17,061 |
| 0.05 (used) | 0.5 to 99.5 | 0.8284 to 0.8366 | 15,268 |
| 0.05 | 2.5 to 97.5 | 0.8294 to 0.8352 | 10,721 |
| 0.1 | 0.1 to 99.9 | 0.8188 to 0.8372 | 19,606 |
| 0.1 | 0.5 to 99.5 | 0.8202 to 0.8366 | 17,678 |
| 0.1 | 2.5 to 97.5 | 0.8223 to 0.8351 | 12,942 |

## Change from v1
- Passed vibration in v1: 15,277
- Passed vibration in v2: 15,268
- Newly passing in v2: 2,351
- Passing in v1 but not in v2: 2,360
  (v1 used a hand-set gravity range of 0.75 to 0.92 g, v2 uses the calculated one)

## Settings used
The settings are project choices made after looking at this export.
```json
{
  "rules_version": "v2 (changes 1-5 of 5)",
  "input_file": "a1_mech.csv.gz",
  "input_sha256": "781a3eed7d0e7728597a0d0f378847d59290bfcd68953496cac5793a800f4d88",
  "local_utc_offset_hours": 5.5,
  "main_period_start_local": "2026-11-02 00:00:00",
  "temperature": {
    "plausible_min_c": 10.0,
    "plausible_max_c": 80.0,
    "sensor_limit_low_c": -54.0,
    "sensor_limit_high_c": 124.0,
    "power_on_value_c": 85.0,
    "jump_window": "10min",
    "jump_min_neighbours": 5,
    "jump_threshold_c": 5.0
  },
  "vibration": {
    "review_low_std_below_g": 0.005,
    "review_high_std_above_g": 1.0,
    "review_kurtosis_above": 50.0,
    "gravity_reference": {
      "quiet_std_below_g": 0.05,
      "lower_percentile": 0.5,
      "upper_percentile": 99.5
    }
  },
  "split": {
    "train_fraction": 0.6,
    "tune_fraction": 0.2
  },
  "model_inputs": {
    "use": [
      "vibration (order statistics across the three axes)"
    ],
    "left_out": [
      "temperature",
      "ae_cps and ae_threshold_used",
      "current",
      "ae_band_*",
      "mic_*"
    ]
  }
}
```
