# Phase B (offline slice): how stable is the training baseline from day to day?

Status labels: **A** Supported (arithmetic or code, checked by the script). **B** Empirical (a measured number on this data only). **C** Not justified (no evidence in this folder). **D** Declared design choice or declared input.

## 1. How to read this report
Numbers come from `results/summary.md`, written by `01_baseline_stability.py`. The figure is `results/fig_b1_baseline_stability.png`; the tables behind it are the CSV files in `results/`. Regimes describe the sensor readings. They are **not** pump states: there is no pump log. Days are local days (UTC+05:30).

## 2. Question
Phase B of the plan is "collect a healthy baseline in the field, then train the Isolation Forest on healthy-only data". We cannot collect new data and no day can be called healthy. What the exported data can show is how much one day differs from another **inside the same sensor regime**, because a baseline built from days that differ a lot depends on which days were collected. Four checks:
1. How does the regime mix change from day to day?
2. Inside R2 (the only regime with a model in step 2b), how far apart are two days?
3. Does a forest trained on the other days score a held-out day higher than it scores held-out messages picked at random?
4. Does the test alarm rate change with the number of training days?

## 3. Inputs and method
| Item | Value | Status |
|---|---|---|
| Data | 22-feature model table, 16,693 messages that passed the vibration checks (step 1) | B |
| Regimes | limits 0.0059, 0.0098, 0.0360 g of the largest axis std, from training days only (step 2b) | D |
| Model | scikit-learn Isolation Forest, defaults, seeds 0 to 4, score = mean of the negative `score_samples` (as step 2) | D |
| Days used for checks 1 to 3 | training and tune days only; check 1 also lists the test days as counts | D |
| Day distance (check 2) | for each of the 22 features, the mean absolute difference between the two days' quantile functions (100 quantile points), in percentile points of the pooled R2 distribution of the days compared, averaged over the 22 features; 0 means identical | D (my own measure, not from a reference) |
| Reference A for check 2 | the same distance between two random halves of one day (sampling noise only; mean of 20 draws) | A |
| Reference B for check 2 | first half against second half of one day in time (adds slow change inside a day) | A |
| Minimum day size | 100 R2 messages for checks 2 and 3; 50 R2 training messages for the learning curve | D (my pick) |
| Check 3 | train on all pooled days except one; share of the held-out day above the 95th percentile of the training scores; reference: the same number of messages picked at random from all pooled days, 10 draws | D |
| Check 4 | every subset of the training days with at least 50 R2 messages (31 subsets); threshold = 99th percentile of the R2 tune scores, as in step 2b; test alarm rate | D |

## 4. Results
| Check | Result | Status |
|---|---|---|
| Training days with R2 messages | 10; only 5 have at least 50 R2 messages (11-06, 11-07, 11-08, 11-11, 11-13) | B |
| Largest R2 training day | 11-13 holds 46.6% of all R2 training messages | B |
| R2 share of passed messages per training day | from 0.0% (11-10) to 79.9% (11-13) | B |
| Day distance inside R2, random halves of one day | median 3.9 (1.6 to 5.3) percentile points | B |
| Day distance inside R2, first half against second half | median 8.6 (4.4 to 16.6) | B |
| Two different training days | median 16.0 (9.0 to 23.0), 10 pairs | B |
| Two different tune days | median 20.2 (7.2 to 23.3), 3 pairs | B |
| One training day and one tune day | median 30.0 (21.3 to 36.1), 15 pairs | B |
| Features that differ most between pooled training days and pooled tune days | std_mid, std_min, band_low_energy_min, total_std, band_low_energy_mid, all about 48 percentile points | B |
| Median `std_max` inside R2 | 0.0120 to 0.0185 g on the five training days; 0.0104 to 0.0119 g on the three tune days | B |
| Held-out day above the 95th percentile of the training scores | 11-06 24.9%, 11-08 20.5%, 11-13 33.2%; random hold-out of the same size 5.0%, 5.1% and 4.9% on average (largest single draw 9.1%) | B |
| Same, other days | 11-07 9.0%, 11-11 4.8%, 11-19 9.0%; 11-20 0.9% and 11-21 0.8%, below the random range (3.4% and 4.1% at the lowest) | B |
| Test alarm rate against number of training days (median) | 2.66% (1 day), 2.74% (2), 2.74% (3), 2.74% (4), 2.66% (5); lowest 2.58%, highest 3.39% over all subsets | B |
| Threshold against number of training days (median) | 0.568, 0.556, 0.563, 0.554, 0.548 | B |
| Reproduction of step 2b with all 1,261 R2 training messages | threshold 0.5179, test alarm rate 2.74% (step 2b: the same) | A |

![Baseline stability](results/fig_b1_baseline_stability.png)

**Figure B1.** (a) Share of passed messages in each regime, by day; coloured lines under the axis mark the training, tune and test days. (b) Distance between each pair of days inside R2, in percentile points (days with at least 100 R2 messages, training and tune only). (c) Share of each held-out day above the 95th percentile of the training scores (dot) against the range over 10 random hold-outs of the same size (grey bar); the dashed line is 5%. (d) Test alarm rate for every subset of the training days; the line joins the medians; the threshold comes from the tune days, so the tune alarm rate is 1% by design.

## 5. What the results support
1. The regime mix changes strongly from day to day. A training day can have almost no R2 messages (11-10) or about 80% (11-13). (B)
2. The R2 training baseline of step 2b rests on few days: five days have at least 50 R2 messages and one day holds 46.6% of them. (B)
3. Inside R2, two different days are further apart than two halves of the same day. The median distance between two different training days (16.0) is about four times the sampling-noise floor (3.9) and about twice the within-day drift (8.6). A training day and a tune day are further apart still (30.0). (B)
4. A forest trained on the other days scores three of the five training days (11-06, 11-08, 11-13) well above random hold-outs of the same size. The baseline depends on which days it contains. (B)
5. In this data the test alarm rate does not change with the number of training days (2.58% to 3.39% over 31 subsets). (B)

## 6. What the results do not support
1. That any day is healthy, or that a day-to-day difference is a pump change. A change of load, flow, mounting or sensor would look the same in these features. (C)
2. That the training and tune days differ because the pump changed. The tune days sit near the lower regime limit (median `std_max` 0.0104 to 0.0119 g against a limit of 0.0098 g, and step 2b found that valley unstable), so part of the difference may be the regime edge and not a change in the machine. This was not separated. (C)
3. That one or two days are enough, or that more days are needed. The flat curve in check 4 is not evidence either way: the threshold is recalibrated on the tune days for every subset, so the test alarm rate mostly reflects the difference between the tune and test days. (C)
4. That 11-20 and 11-21 are well covered by other days. They are near copies of each other (distance 7), so holding one out leaves its twin in the training set, which explains their low held-out shares. (B for the distance, C for any wider claim)
5. Any significance statement. The comparisons are descriptive. Consecutive messages are correlated, so the random-half floor understates the noise; the time-half reference is the more cautious one. Only 8 days enter checks 2 and 3. (C)

## 7. Open problems
- A pump on/off or load log, to say what each day was. Without it a day-to-day difference has no explanation.
- The online part of Phase B: field collection of a baseline over days with known conditions, not done.
- Whether the regime limit at 0.0098 g (an unstable valley) should be moved or replaced, since it sits where the tune days lie. Not tested.
- A stopping rule for "enough baseline days". None is justified by this data. A rule would have to use a measure of day-to-day change; the distance of check 2 is one candidate, not validated.

## 8. Thesis wording (use as written)
"Inside the vibration regime used for the baseline (R2), the exported days were not interchangeable. The mean distance between the feature distributions of two different training days (median 16.0 percentile points) was about four times the distance between two random halves of one day (3.9) and about twice the distance between the first and second half of a day (8.6); training and tune days were further apart (30.0). Only five training days held at least 50 messages in this regime, and one of them held 46.6% of them. A forest trained on the other days scored three of the five training days well above random hold-outs of the same size. The test alarm rate did not change with the number of training days (2.58% to 3.39%), but the threshold was recalibrated on the tune days each time, so this does not show how many days are enough. Because no pump log exists, the differences between days cannot be attributed to the pump."

## 9. Reference
No outside source is used. The distance measure is defined in section 3 and is my own; it is a mean absolute difference of quantile functions (a one-dimensional Wasserstein-1 distance on percentile ranks) averaged over features. It was not compared with a published method.

## 10. Reproduce
```
cd research/a1_mechanical/09_phase_b
python 01_baseline_stability.py
```
Needs `data/processed/a1_model_table_v2.csv.gz` (step 1) and `02_isolation_forest/results/regimes_summary.md` (step 2b), plus `scikit-learn`, `pandas`, `numpy` and `matplotlib`. Takes about 50 seconds. Writes `results/summary.md`, five CSV files and `results/fig_b1_baseline_stability.png`.
