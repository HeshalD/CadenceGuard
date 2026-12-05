# Step 3: gate replay and response to artificial amplitude increases

Tier 0 gate on total vibration size, Tier 1 Isolation Forest from step 2.
The disturbance is an exact amplitude scaling of the vibration part of every axis.
It is NOT a real fault. Rates here describe this artificial change only.

- Isolation Forest threshold (99th percentile of tune scores): 0.7332
- Training messages: 7,839

## Gate thresholds (total_std in g, from training messages only)
| Rule | Threshold |
|---|---:|
| 99.0th percentile (main) | 0.8919 |
| 95th percentile | 0.3854 |
| 99.9th percentile | 1.8605 |
| mean + 3 SD | 0.7081 |
| 1.25 x mean | 0.1801 |

## Why the proposed AE counts-per-second gate is not replayed
- Main-period messages with an AE count: 42,897
- Share with a count from 240 to 250: 85.0%
- 1st to 99th percentile of the count: 225 to 250
- The count is set by the threshold rule, not by the signal, so it cannot gate anything.
- The gate below is a substitute built on vibration size (total_std).

## Replay of unmodified messages
Escalation = share of messages the gate sends to the Isolation Forest.
'IF alarms blocked' = share of messages the Isolation Forest alone would alarm that the gate keeps closed.

| Gate rule | Split | Escalated | IF alone alarms | End-to-end alarms | IF alarms blocked by gate |
|---|---|---:|---:|---:|---:|
| 99.0th percentile (main) | train | 1.0% | 1.16% | 0.41% | 64.8% (59 of 91) |
| 99.0th percentile (main) | tune | 0.3% | 1.02% | 0.22% | 78.6% (22 of 28) |
| 99.0th percentile (main) | test | 0.0% | 0.25% | 0.05% | 80.0% (12 of 15) |
| 95th percentile | train | 5.0% | 1.16% | 1.08% | 6.6% (6 of 91) |
| 95th percentile | tune | 3.5% | 1.02% | 0.95% | 7.1% (2 of 28) |
| 95th percentile | test | 0.9% | 0.25% | 0.23% | 6.7% (1 of 15) |
| 99.9th percentile | train | 0.1% | 1.16% | 0.04% | 96.7% (88 of 91) |
| 99.9th percentile | tune | 0.0% | 1.02% | 0.00% | 100.0% (28 of 28) |
| 99.9th percentile | test | 0.0% | 0.25% | 0.00% | 100.0% (15 of 15) |
| mean + 3 SD | train | 1.8% | 1.16% | 0.66% | 42.9% (39 of 91) |
| mean + 3 SD | tune | 1.2% | 1.02% | 0.62% | 39.3% (11 of 28) |
| mean + 3 SD | test | 0.3% | 0.25% | 0.13% | 46.7% (7 of 15) |
| 1.25 x mean | train | 39.4% | 1.16% | 1.16% | 0.0% (0 of 91) |
| 1.25 x mean | tune | 9.2% | 1.02% | 1.02% | 0.0% (0 of 28) |
| 1.25 x mean | test | 2.0% | 0.25% | 0.25% | 0.0% (0 of 15) |

## Why the response is weak: how wide the training windows are
- Training total_std: median 0.160 g, 99th percentile 0.892 g, maximum 2.792 g
- Share of training windows with total_std above 0.1 g: 52.8%
- Test windows outside the very low state: median total_std 0.0143 g
- At k = 3, share of those windows beyond the training maximum in any std or energy feature: 0.9%
- At k = 10, share of those windows beyond the training maximum in any std or energy feature: 5.4%

## Response to amplitude scaling k (main gate: 99.0th percentile (main))
Share of base windows detected. k = 1 is the unmodified false-alarm rate.

### test messages, not very low state (n = 2,150)

| k | Gate opens | IF alone alarms | End-to-end alarms |
|---:|---:|---:|---:|
| 1.0 | 0.1% | 0.7% | 0.1% |
| 1.1 | 0.2% | 0.8% | 0.2% |
| 1.25 | 0.8% | 1.2% | 0.5% |
| 1.5 | 1.6% | 1.8% | 1.0% |
| 2.0 | 2.3% | 2.2% | 1.3% |
| 3.0 | 4.1% | 2.7% | 2.6% |
| 5.0 | 5.6% | 3.1% | 3.1% |
| 10.0 | 6.3% | 3.5% | 3.3% |

### test messages, very low state (n = 3,961)

| k | Gate opens | IF alone alarms | End-to-end alarms |
|---:|---:|---:|---:|
| 1.0 | 0.0% | 0.0% | 0.0% |
| 1.1 | 0.0% | 0.0% | 0.0% |
| 1.25 | 0.0% | 0.0% | 0.0% |
| 1.5 | 0.0% | 0.0% | 0.0% |
| 2.0 | 0.0% | 0.0% | 0.0% |
| 3.0 | 0.0% | 0.0% | 0.0% |
| 5.0 | 0.0% | 0.0% | 0.0% |
| 10.0 | 0.0% | 0.0% | 0.0% |

## Sensitivity to the gate rule (end-to-end alarms, test messages not in the very low state)

| Gate rule | k = 1.5 | k = 2.0 | k = 3.0 |
|---|---:|---:|---:|
| 99.0th percentile (main) | 1.0% | 1.3% | 2.6% |
| 95th percentile | 1.8% | 2.2% | 2.7% |
| 99.9th percentile | 0.0% | 0.1% | 1.2% |
| mean + 3 SD | 1.1% | 1.5% | 2.7% |
| 1.25 x mean | 1.8% | 2.2% | 2.7% |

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
  "if_threshold_percentile": 99.0,
  "gate_percentile": 99.0,
  "scales": [
    1.0,
    1.1,
    1.25,
    1.5,
    2.0,
    3.0,
    5.0,
    10.0
  ]
}
```
