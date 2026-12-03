# Step 1b: cleaning summary, rules v2 (changes 1 and 2 of 5)

- All messages: 42,964
- Main period (from 2026-11-02 00:00:00 local): 42,897
- Earlier messages, kept but not used: 67

All figures below are for the main period.
One message can fail several checks, so rows do not add up to the totals.

## Temperature: reject checks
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
| Gravity outside range | 14,620 | 34.1% |

## Vibration: review only (not rejected on this alone)
| Check | Messages | Share |
|---|---:|---:|
| Spiky window (kurtosis above review level) | 15,461 | 36.0% |
| Very low vibration | 5,788 | 13.5% |
| Very high vibration | 8,798 | 20.5% |

## Passed the checks
- Vibration: 24,538 (57.2%)
- Temperature: 33,450 (78.0%)
- Both: 17,898 (41.7%)

Passing does not prove a reading is correct. It means these checks found no problem.

## Change from v1
- Passed vibration in v1: 15,277
- Passed vibration in v2: 24,538
- Newly passing in v2: 9,261
- Passing in v1 but not v2: 0 (should be 0 for this change)
- Newly passing that are also flagged spiky: 8,517
- First copies of repeated sets (v1 rejected them, v2 does not): 1,735
- First copies that now pass all vibration checks: 1,227

## Settings used
The limits are project assumptions chosen after looking at this export.
```json
{
  "rules_version": "v2 (changes 1-2 of 5: kurtosis spikes review-only; repeats reject later copies only)",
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
    "gravity_min_g": 0.75,
    "gravity_max_g": 0.92,
    "review_low_std_below_g": 0.005,
    "review_high_std_above_g": 1.0,
    "review_kurtosis_above": 50.0
  }
}
```
