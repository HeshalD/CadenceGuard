# Step 1: cleaning summary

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
| Repeated feature set | 11,547 | 26.9% |
| Extreme spike | 15,461 | 36.0% |
| Gravity outside range | 14,620 | 34.1% |

## Vibration: review only (not rejected on this alone)
| Check | Messages | Share |
|---|---:|---:|
| Very low vibration | 5,788 | 13.5% |
| Very high vibration | 8,798 | 20.5% |

## Passed the checks
- Vibration: 15,277 (35.6%)
- Temperature: 33,450 (78.0%)
- Both: 10,556 (24.6%)

Passing does not prove a reading is correct. It means these checks found no problem.

## Settings used
The limits are project assumptions chosen after looking at this export.
```json
{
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
    "spike_kurtosis_above": 50.0,
    "gravity_min_g": 0.75,
    "gravity_max_g": 0.92,
    "review_low_std_below_g": 0.005,
    "review_high_std_above_g": 1.0
  }
}
```
