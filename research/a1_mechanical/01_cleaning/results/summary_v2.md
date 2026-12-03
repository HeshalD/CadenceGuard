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
| Gravity too far from the previous-24h median (or no reference) | 24,445 | 57.0% |
|    of which: too little earlier reference data | 6,022 | 14.0% |

## Vibration: review only (not rejected on this alone)
| Check | Messages | Share |
|---|---:|---:|
| Spiky window (kurtosis above review level) | 15,461 | 36.0% |
| Very low vibration | 5,788 | 13.5% |
| Very high vibration | 8,798 | 20.5% |

## Passed the checks
- Vibration: 16,693 (38.9%)
- Temperature: 33,450 (78.0%)
- Both: 11,524 (26.9%)
- Passed vibration AND flagged spiky: 1,674
- Passed vibration AND very high vibration: 29
- Passed vibration AND very low vibration: 5,511

Passing does not prove a reading is correct. It means these checks found no problem.

## Gravity check (follows slow drift, earlier messages only)
- Allowed distance from the previous-24h median of quiet messages: 0.0042 g
- Training messages used to set the distance: 3,604

## Train, tune and test split (whole local days, in time order)
| Split | Days | Messages | Passed vibration | Passed share | Quiet messages rejected on gravity |
|---|---:|---:|---:|---:|---:|
| train (2026-11-02 to 2026-11-18) | 13 | 27,235 | 7,839 | 28.8% | 109 of 3,694 (3.0%) |
| tune (2026-11-19 to 2026-11-22) | 4 | 7,371 | 2,743 | 37.2% | 0 of 2,433 (0.0%) |
| test (2026-11-23 to 2026-11-27) | 5 | 8,291 | 6,111 | 73.7% | 30 of 5,946 (0.5%) |

## Sensitivity of the gravity check to its chosen settings
Counts main-period messages that are not missing, not repeats and pass the gravity check.
| Tracking window | Tolerance percentile | Tolerance (g) | Passed vibration |
|---|---:|---:|---:|
| 12h | 99.0 | 0.0036 | 14,973 |
| 12h | 99.5 | 0.0043 | 15,275 |
| 12h | 99.9 | 0.0055 | 15,685 |
| 24h | 99.0 | 0.0038 | 16,492 |
| 24h (used) | 99.5 | 0.0042 | 16,693 |
| 24h | 99.9 | 0.0055 | 17,164 |
| 48h | 99.0 | 0.0041 | 16,729 |
| 48h | 99.5 | 0.0044 | 16,863 |
| 48h | 99.9 | 0.0050 | 17,083 |

## Change from v1
- Passed vibration in v1: 15,277
- Passed vibration in v2: 16,693
- Newly passing in v2: 2,361
- Passing in v1 but not in v2: 945
  (v1 used a hand-set gravity range of 0.75 to 0.92 g, v2 tracks gravity over time)

## Settings used
The settings are project choices made after looking at this export.
```json
{
  "rules_version": "v2 (changes 1-5; gravity check follows slow drift using earlier messages only)",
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
      "tracking_window": "24h",
      "min_reference_messages": 30,
      "tolerance_percentile": 99.5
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
