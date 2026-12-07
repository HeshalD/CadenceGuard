# Phase B (offline slice): stability of the training baseline

Regimes describe the sensor readings. They are NOT pump states (no pump log exists). Days are local days (UTC+05:30).

## Environment
- Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scikit-learn 1.9.1
- Isolation Forest defaults, seeds [0, 1, 2, 3, 4], score = mean of -score_samples over the seeds; 22 features; regime limits (g) [0.0059, 0.0098, 0.036]

## Q1. Regime mix per day (passed messages)

| Split | Day | R0 | R1 | R2 | R3 | Total | R2 share |
|---|---|---:|---:|---:|---:|---:|---:|
| train | 11-05 | 3 | 85 | 2 | 38 | 128 | 1.6% |
| train | 11-06 | 0 | 267 | 237 | 227 | 731 | 32.4% |
| train | 11-07 | 75 | 156 | 134 | 206 | 571 | 23.5% |
| train | 11-08 | 118 | 119 | 132 | 274 | 643 | 20.5% |
| train | 11-09 | 326 | 5 | 14 | 208 | 553 | 2.5% |
| train | 11-10 | 527 | 1 | 1 | 1724 | 2253 | 0.0% |
| train | 11-11 | 114 | 34 | 104 | 1079 | 1331 | 7.8% |
| train | 11-12 | 378 | 3 | 18 | 414 | 813 | 2.2% |
| train | 11-13 | 1 | 1 | 588 | 146 | 736 | 79.9% |
| train | 11-18 | 0 | 3 | 31 | 46 | 80 | 38.8% |
| tune | 11-19 | 0 | 228 | 134 | 138 | 500 | 26.8% |
| tune | 11-20 | 9 | 309 | 443 | 120 | 881 | 50.3% |
| tune | 11-21 | 2 | 413 | 862 | 55 | 1332 | 64.7% |
| tune | 11-22 | 1 | 0 | 4 | 25 | 30 | 13.3% |
| test | 11-24 | 1 | 661 | 490 | 43 | 1195 | 41.0% |
| test | 11-25 | 881 | 9 | 739 | 129 | 1758 | 42.0% |
| test | 11-26 | 2427 | 2 | 8 | 41 | 2478 | 0.3% |
| test | 11-27 | 657 | 0 | 3 | 20 | 680 | 0.4% |

Training days with R2 messages: 10; with at least 50 R2 messages: 5. The largest training day in R2 holds 46.6% of all R2 training messages (11-13).

## Q2. How far apart are two days inside R2?

Days with at least 100 R2 messages in the training and tune splits: 11-06 (train, n=237), 11-07 (train, n=134), 11-08 (train, n=132), 11-11 (train, n=104), 11-13 (train, n=588), 11-19 (tune, n=134), 11-20 (tune, n=443), 11-21 (tune, n=862).
Measure: mean over the 22 features of the mean absolute difference between the two days' quantile functions, in percentile points of the pooled R2 distribution of these days (0 = identical).

| Comparison | Pairs | Median (min to max), percentile points |
|---|---:|---|
| Random halves of one day (sampling noise only, mean of 20 draws per day) | 8 | 3.9 (1.6 to 5.3) |
| First half against second half of one day (adds drift inside a day) | 8 | 8.6 (4.4 to 16.6) |
| Two different days, both training | 10 | 16.0 (9.0 to 23.0) |
| Two different days, both tune | 3 | 20.2 (7.2 to 23.3) |
| One training day and one tune day | 15 | 30.0 (21.3 to 36.1) |
| All pairs of different days | 28 | 23.3 (7.2 to 36.1) |

Per-day R2 summary (median, with 10th to 90th percentile), same days:

| Day | Split | R2 messages | std_max (g) | total_band_low | total_band_mid | total_band_high | Random-half distance | Time-half distance |
|---|---|---:|---|---|---|---|---:|---:|
| 11-06 | train | 237 | 0.01846 (0.015 to 0.0238) | 301 (197 to 467) | 11.11 (9.67 to 13.1) | 0.5423 (0.462 to 0.758) | 3.3 | 4.4 |
| 11-07 | train | 134 | 0.01525 (0.0126 to 0.0206) | 218 (142 to 317) | 10.94 (9.16 to 14) | 0.4717 (0.402 to 0.674) | 4.4 | 8.6 |
| 11-08 | train | 132 | 0.01755 (0.0141 to 0.0241) | 258.7 (182 to 477) | 14.58 (12.4 to 18.9) | 0.5752 (0.481 to 0.848) | 4.4 | 9.7 |
| 11-11 | train | 104 | 0.01201 (0.0104 to 0.0152) | 145.7 (107 to 185) | 11.01 (8.54 to 19) | 0.4704 (0.41 to 0.593) | 5.3 | 12.1 |
| 11-13 | train | 588 | 0.01569 (0.0125 to 0.02) | 223.7 (150 to 337) | 20.47 (15.5 to 29.4) | 0.5476 (0.453 to 0.653) | 1.8 | 8.1 |
| 11-19 | tune | 134 | 0.01042 (0.0099 to 0.0118) | 89.14 (77.1 to 108) | 16.5 (13.5 to 26.9) | 0.5069 (0.439 to 0.612) | 4.7 | 16.6 |
| 11-20 | tune | 443 | 0.01192 (0.0111 to 0.0125) | 111 (97.6 to 121) | 13.3 (12.2 to 14.5) | 0.5514 (0.499 to 0.604) | 2.3 | 8.6 |
| 11-21 | tune | 862 | 0.01191 (0.0113 to 0.0125) | 107.3 (97 to 119) | 13.33 (12 to 14.6) | 0.5479 (0.494 to 0.603) | 1.6 | 5.9 |

Training days (pooled) against tune days (pooled): features with the largest quantile distance (percentile points):

| Feature | Distance |
|---|---:|
| std_mid | 48.8 |
| std_min | 48.5 |
| band_low_energy_min | 48.4 |
| total_std | 48.3 |
| band_low_energy_mid | 48.1 |

## Q3. A forest trained on the other days, scored on a held-out day

Share of held-out messages scoring above the 95th percentile of the training scores (5% would be expected if the held-out messages looked like the training ones). Random hold-out: the same number of messages picked at random from all of these days, 10 draws. Training on the rest each time.

| Held-out day | Split | Messages | Held-out day | Random hold-out, mean (min to max) |
|---|---|---:|---:|---|
| 11-06 | train | 237 | 24.9% | 5.0% (3.0% to 7.6%) |
| 11-07 | train | 134 | 9.0% | 4.6% (1.5% to 6.7%) |
| 11-08 | train | 132 | 20.5% | 5.1% (2.3% to 9.1%) |
| 11-11 | train | 104 | 4.8% | 4.7% (1.9% to 7.7%) |
| 11-13 | train | 588 | 33.2% | 4.9% (3.4% to 6.0%) |
| 11-19 | tune | 134 | 9.0% | 5.4% (1.5% to 11.9%) |
| 11-20 | tune | 443 | 0.9% | 4.7% (3.4% to 6.8%) |
| 11-21 | tune | 862 | 0.8% | 5.0% (4.1% to 7.0%) |

Across days: median held-out-day share 9.0%; random hold-out median 4.9% (all draws).

## Q4. Learning curve over training days (R2)

Training days with at least 50 R2 training messages: 11-06 (n=237), 11-07 (n=134), 11-08 (n=132), 11-11 (n=104), 11-13 (n=588). Every subset of these days is trained (31 subsets x 5 seeds). Threshold = 99th percentile of the R2 tune scores (1443 messages). Test alarm rate is shown to describe the curve; nothing is chosen from it.

| Days in training | Subsets | Training messages (median) | Threshold, median (min to max) | Test alarm rate, median (min to max) |
|---:|---:|---:|---|---|
| 1 | 5 | 134 | 0.568 (0.559 to 0.625) | 2.66% (2.58% to 3.39%) |
| 2 | 10 | 370 | 0.556 (0.494 to 0.608) | 2.74% (2.58% to 2.82%) |
| 3 | 10 | 825 | 0.563 (0.497 to 0.581) | 2.74% (2.58% to 2.74%) |
| 4 | 5 | 1061 | 0.554 (0.511 to 0.559) | 2.74% (2.74% to 2.74%) |
| 5 | 1 | 1195 | 0.548 (0.548 to 0.548) | 2.66% (2.66% to 2.66%) |

Check against step 2b: all 1261 R2 training messages (days with fewer than 50 included): threshold 0.5179, test alarm rate 2.74% (step 2b: 0.5179 and 2.74%).

