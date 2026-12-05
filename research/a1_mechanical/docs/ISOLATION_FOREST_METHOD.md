# A1 Isolation Forest method and evidence (step 2)

Version: step 2, run 2026-12-05 on the cleaning v2 model table (`CLEANING_METHOD.md`, sections 7 to 9)
Status: Exploratory. The model learns what the training days look like. It is not a fault detector, and nothing here shows that it detects a fault.

## 1. How to read this report

This report follows the same rules as `CLEANING_METHOD.md`. Every choice has one status:

| Status | Meaning |
|---|---|
| A: Supported | Follows from the published algorithm, the code, mathematics or a directly reproducible data property. The stated limit of the claim still applies |
| B: Empirical | Observed in this export. It describes this data and has no independent calibration or validation |
| C: Not justified | A chosen number with no adequate evidence |
| D: Declared design choice | A choice made for a stated purpose, written down before the results that depend on it, with a sensitivity analysis. It is not evidence that the choice is correct |

"Alarm" means only that a message scored above a threshold, that is, it looks different from the training days. It does not mean a fault, a pump state or a pump condition.

## 2. What step 2 asks

Question: can a model trained only on screened, presumed-normal vibration messages give a stable alarm rate on days it has not seen?

What step 2 can show: how often the model alarms on training, tune and test days, and how that changes with the threshold.
What step 2 cannot show: that an alarm means a fault, or that a quiet score means health. There are no fault labels and no pump state log.

## 3. Data and inputs

- Source: `data/processed/a1_model_table_v2.csv.gz` (made by `01_cleaning/06_model_table_v2.py`). Only messages that passed cleaning v2 are in it: 16,693 messages.
- Split by whole local days in time order (`CLEANING_METHOD.md`, 7.6): train 7,839 messages (2 to 18 Nov), tune 2,743 (19 to 22 Nov), test 6,111 (23 to 27 Nov).
- Features: 22, listed in section 11. Each is independent of the order of the three axes (sorted min, mid, max of std, skewness, kurtosis and three band energies, plus total_std and three total band energies). Mean, rms, rss, ss, shape, crest and impulse factors, and variance are left out because the raw signal contains gravity (`CLEANING_METHOD.md`, 7.3). Status A for the reason, D for the final list.
- Temperature, acoustic emission, current and microphone are not inputs (`CLEANING_METHOD.md`, 7.5).

## 4. Method

### 4.1 The algorithm (status A)

Isolation Forest (Liu, Ting and Zhou 2008 [1]) builds many random trees. Each tree splits the data by picking a feature and a random split value. A point that is separated from the others after few splits is unusual. The score used here is the negative of scikit-learn's `score_samples`, which is the anomaly score of the original paper: higher means more unusual [2].

Trees split on one feature at a time, so the scale of a feature does not change the result. No scaling is applied.

### 4.2 Settings (status D)

| Item | Choice | Reason |
|---|---|---|
| Model settings | scikit-learn defaults (100 trees, max_samples "auto" = 256, max_features 1.0, no bootstrap) | With no labels there is nothing to tune against. Defaults avoid tuning on the test days |
| Training data | train split only | Tune and test days are never fitted |
| Seeds | 0, 1, 2, 3, 4 | One forest depends on its random seed. Averaging the score over five forests reduces that dependence |
| Score | mean over the five seeds | As above |
| Threshold | 99th percentile of the tune scores | About 1% of tune messages alarm by construction. The test rate is then not tuned |

### 4.3 Presumed-normal training data (status D)

The training messages are assumed to be normal. This is an assumption, not a measurement: no pump log, fault label or inspection record exists. Two parts of the training data deserve a note:
- 1,538 training messages (19.6%) are in the very low vibration state (largest axis std below 0.005 g, `CLEANING_METHOD.md`, 9.3).
- 1,074 training messages (13.7%) carry the spike review flag (`vib_review_spike`). They are labelled, not removed.

### 4.4 Reporting groups (not model inputs)

- Very low vibration: flag `vib_review_low` (largest axis std below 0.005 g).
- Spiky: flag `vib_review_spike` (kurtosis above 50).
- Day: local day (UTC+05:30).

These groups only split the alarm counts. The model never sees them.

## 5. Results

### 5.1 Alarm rates at the main threshold (0.7332)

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

The test alarm rate per seed is 0.2% for all five seeds, so seed choice does not change the test rate (status B).

### 5.2 Sensitivity to the threshold percentile

| Threshold (percentile of tune scores) | Value | Train | Tune | Test | Test, other | Test, spiky |
|---|---:|---:|---:|---:|---:|---:|
| 95.0 | 0.5990 | 4.9% | 5.0% | 1.0% | 2.8% | 22.6% |
| 99.0 (main) | 0.7332 | 1.2% | 1.0% | 0.2% | 0.7% | 5.6% |
| 99.9 | 0.8046 | 0.2% | 0.1% | 0.0% | 0.1% | 0.8% |

The very low vibration group has 0.0% alarms at all three thresholds, in train, tune and test.

### 5.3 Alarm rate per day (main threshold)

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

The 13.3% on 22 November is 4 alarms out of 30 messages and says little.

## 6. What the results support

1. The model is stable across seeds at this threshold (status B). The alarm rate on the tune days is 1.0% by construction, and the training rate is 1.2%, which is close to the tune rate and gives no sign of strong overfitting to the training days.
2. The test rate (0.2%) is below the 1% target. Two facts in the tables go with it: 3,961 of the 6,111 test messages (64.8%) are in the very low vibration state, which never alarms, and the test messages outside that state alarm at 0.7%. The test days are mostly quiet, so the headline 0.2% mostly reflects the share of quiet messages. This is a reading of the tables and was not tested further.
3. Spiky windows alarm 5.6% to 8.4% of the time at the main threshold, against 1.0% to 1.2% overall in train and tune. At the 95th percentile threshold the rate is 22.6% to 41.3%. The model finds spiky windows more unusual than most. Whether those windows are real impulses or read errors is not known (`CLEANING_METHOD.md`, section 10, item 5).
4. The very low vibration state is never unusual to this model (0.0% alarms in train, tune and test). That is expected: 1,538 of its messages are in the training data.

## 7. What the results do not support

- They do not show that an alarm means a fault. No fault is present in the data as far as we know, and none is labelled.
- They do not show that a quiet score means a healthy pump. The very low state looks the same whether the pump was off or the current channel does not respond (`CLEANING_METHOD.md`, 9.3). The model cannot separate these and treats both as normal.
- They do not give a confidence interval. Messages arrive every 30 seconds and are strongly related to each other in time, so the effective number of independent observations is much smaller than the message counts. The rates above treat messages as if they were independent and are therefore more precise on paper than in fact. This was not quantified.
- The threshold is calibrated on four tune days. Only 12 tune messages are in the very low state, so the threshold reflects mostly the other state.
- No real fault was tested. Step 3 tests one artificial disturbance and finds a weak response (`GATE_TEST_METHOD.md`).

## 8. Open problems

1. "Normal" is not defined. The training days are presumed normal because they were collected, not because they were confirmed. This is the main limit of every result here and is the reason for the regime analysis (`CLEANING_METHOD.md`, 9.4).
2. Whether the 1,074 spiky training windows are real or errors. If they are errors, they teach the model a wrong "normal".
3. Day-to-day variation is large (0.0% to 3.1% on days with at least 80 messages). The cause was not tested.
4. No uncertainty interval accounts for the time correlation of messages.
5. The scikit-learn version is not written into `results/summary.md`. Defaults can change between versions. Record the version with the results.
6. The model was fitted on one deployment over three weeks. It says nothing about other pumps.

## 9. Wording for the thesis

An Isolation Forest was fitted to 22 axis-order-independent vibration features from screened messages of the first thirteen days, with scikit-learn defaults and five random seeds (mean score). The alarm threshold was set at the 99th percentile of scores on four later days and applied unchanged to five further days. The alarm rate was 1.2% on training days, 1.0% on tune days (by construction) and 0.2% on test days; most test messages were in a very low vibration state that the model never flags. The training data were presumed normal and not confirmed, and no fault labels or pump state log were available. An alarm therefore means that a message differs from the training days, and no conclusion about faults can be drawn from these results.

## References

1. Liu FT, Ting KM, Zhou Z-H. Isolation Forest. 2008 Eighth IEEE International Conference on Data Mining, 2008. https://doi.org/10.1109/ICDM.2008.17 (record checked at Crossref; the paper itself was not read for this report)
2. scikit-learn documentation, `sklearn.ensemble.IsolationForest` (parameters and the `score_samples` convention). https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html (not re-read for this report; check the sign convention and defaults against the version you installed)

## 10. Reproduce

From `research/a1_mechanical/02_isolation_forest` with the project environment (`scikit-learn>=1.4`):

```
..\..\..\.venv\Scripts\python 01_train_and_score.py
```

Expected: threshold 0.7332; train 1.2%, tune 1.0%, test 0.2%; test spiky 5.6%. The output is `results/summary.md`. Inputs `a1_model_table_v2.csv.gz` and `a1_flagged_v2.csv.gz` come from `01_cleaning/06_model_table_v2.py` and `04_flag_v2.py`.

## 11. Feature list

`std_min`, `std_mid`, `std_max`, `skewness_min`, `skewness_mid`, `skewness_max`, `kurtosis_min`, `kurtosis_mid`, `kurtosis_max`, `band_low_energy_min`, `band_low_energy_mid`, `band_low_energy_max`, `band_mid_energy_min`, `band_mid_energy_mid`, `band_mid_energy_max`, `band_high_energy_min`, `band_high_energy_mid`, `band_high_energy_max`, `total_std`, `total_band_low`, `total_band_mid`, `total_band_high`.
