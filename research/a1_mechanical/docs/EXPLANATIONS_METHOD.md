# Steps 4c and 4d: LIME explanations of Isolation Forest alarms, and a one-feature threshold comparison (Tier 2, gateway)

Status labels: **A** Supported (checked by a test in this folder). **B** Empirical (a measured number on this data only). **C** Not justified (no evidence in this folder). **D** Declared design choice (chosen before the result, not derived).

## 1. How to read this report
Every statement carries a status. Numbers come from `results/summary.md`, written by `01_explain_alarms.py` (run 2026-12-06; lime 0.2.0.1, scikit-learn 1.9.1). LIME explains the **model's score**. It does not explain the pump.

## 2. Question
When the Isolation Forest alarms on a 30 s window, can LIME name the features that made the window look unusual, and can we trust that statement? The Implementation Plan places explanations at the Pi gateway (Tier 2), not on the ESP32.

## 3. Method
| Item | What was done | Status |
|---|---|---|
| Explained quantity | Mean anomaly score of the five step 2 forests (higher = more unusual) | D |
| Explainer | `LimeTabularExplainer`, regression mode, library defaults, 5,000 samples, trained on the training split, seed 0 | D |
| A "reason" | One of the three features with the largest positive weight | D |
| Windows explained | All 134 alarms (train 91, tune 28, test 15), threshold 0.7332 from step 2 | D |
| Scoring | Compact exported forests of step 4b (equal to scikit-learn within 1e-9, asserted at the start of the script) | A |

## 4. Results
| Check | Result | Reference | Status |
|---|---|---|---|
| Fidelity (R squared of LIME's local model) | median 0.79, 10th to 90th percentile 0.78 to 0.80, none below 0.5 | none declared in advance | B |
| Reasons named | band_high_energy_min and _max in 134 of 134 alarms, _mid in 107, total_band_high in 27 | | B |
| Alarms whose three reasons are exactly high-band min, mid, max | 80% | a fixed answer that ignores the window | B |
| Stability, 40 alarms, 10 LIME seeds: overlap of reason sets (Jaccard, median) | 0.73 | 1.00 = identical | B |
| Same top reason in at least 8 of 10 seeds | 25% of windows (0% in all 10) | | B |
| Known cause, exact amplitude scaling x3: all three reasons are changed features | 42 of 42 | chance 36.4% | B |
| Same, x10 | 60 of 60 | chance 36.4% | B |
| Agreement with occlusion (feature replaced by training median), overlap of top 3 | 25% | chance 14% | B |
| Same top reason as occlusion | 18% | chance 5% | B |
| Time per explanation on this computer | median 0.15 s, maximum 0.22 s | not Pi time | B |

All 15 test alarms are high-band-energy values at the 97th to 100th training percentile. 14 of them fall between 2026-11-24 23:44 and 2026-11-25 17:05 (UTC+05:30), one on 2026-11-27 02:19 (table in `results/summary.md`).

## 5. What the results support
1. LIME's local model follows the forest well near each alarm (R squared about 0.8). (B)
2. The named reasons agree with the one cause that is known exactly: after amplitude scaling, LIME names std or band-energy features, never skewness or kurtosis. (B)
3. The set of reasons is fairly stable across LIME seeds (Jaccard 0.73). (B) Which band is named is not specific: see section 8.
4. Explaining one alarm is cheap on a computer (0.15 s). (B)

## 6. What the results do not support
1. **The known-cause test is weak.** 80% of all alarms get the same three reasons, so a fixed answer "high-band energy" would also score 42 of 42 and 60 of 60. The test shows LIME is not wrong. It does not show LIME looks at the window. (C)
2. **The order of reasons is not stable.** The same top reason in 8 of 10 seeds for only 25% of windows. Report the set, not "the main reason". (B)
3. **LIME and occlusion disagree** (25% overlap, 14% chance). Which one is closer to the forest is not decided. Occlusion with a median is itself a poor reference when features are correlated (min, mid and max of one band move together). That reason is not tested. (C)
4. The reasons say the high-band energy is far above training windows (97th to 100th percentile). They do not say a fault, a bearing problem or a pump state. The features are signal summaries. (C)
5. Nothing here shows that the explanation helps an operator. No user was asked. (C)
6. Pi timing is not measured. (C)

## 7. Open problems
- The first open problem of step 4c (is the forest only a one-feature threshold?) is tested in section 8 below.
- LIME perturbs each feature separately; real windows have min, mid and max moving together. Perturbed samples may be windows that never occur.
- Quartile bins of heavy-tailed energy features put every large value in one bin. Weights then say "above the top quartile", not how far above.
- No real fault is in the data. Whether the reasons would change for a real fault is unknown.

## 8. Step 4d: is the forest more than a one-feature threshold? (`02_threshold_comparison.py`)
Method (D): for each of the 22 features, alarm when the value is above that feature's 99th percentile on the tune split. This is the same rule that sets the forest threshold, so on tune both alarm on about 1% of windows. Features are ranked by overlap on train and tune only. Test is not used to choose.

| Result | Value | Status |
|---|---|---|
| Best single feature by overlap on train + tune | total_band_mid | B |
| Alarms in both, forest 91 / 28 / 15 (train / tune / test) | 73 / 26 / 10 | B |
| Forest only | 18 / 2 / 5 | B |
| Threshold only | 7 / 2 / 1 | B |
| Spearman rho, forest score vs total_band_mid | 0.74 / 0.58 / 0.61 | B |
| Overlap on test (of 15) for the 13 energy features | 7 to 12 | B |
| Overlap on test (of 15) for skewness and kurtosis rules | 0 to 3 | B |
| Spearman correlation among the 9 band-energy features | median 0.88, range 0.80 to 0.96 | B |
| Forest alarms above the tune 99th percentile in all three band totals (low, mid, high) | 40% | B |
| Forest-only alarms (25 windows, all splits): features with the highest median training percentile | band_low_energy_max 100%, total_band_low 100%, band_low_energy_mid and _min 99%, band_mid_energy_min 99% | B |

What this supports:
1. On this data the forest is mostly a "large band energy" detector. A threshold on one energy feature reproduces 73 of 91, 26 of 28 and 10 of 15 of its alarms. (B)
2. The forest does raise alarms a single mid-band threshold misses: 25 windows, mostly with very large low-band energy. Whether these are useful alarms is not known. (B)
3. **Correction to section 4:** LIME named high-band features, but a mid-band threshold matches the forest better, and all band energies move together (median correlation 0.88). "High band" is therefore **not** a specific finding. The honest statement is that the alarmed windows have large energy in all bands. (B)

What this does not support:
1. That the forest is better or worse than a threshold. No fault is in the data, so overlap says how alike two rules are, not which is right. (C)
2. That total_band_mid is the best single feature in general. It is the best of 22 on train and tune, chosen from many tries, and was not tested on a fresh period. (C)
3. That the forest should be replaced by a threshold. The forest uses all 22 features and catches 25 windows the rule misses. Its extra value is not shown. (C)

## 9. Thesis wording (use as written)
"For each Isolation Forest alarm, LIME [3] produced a local linear explanation of the anomaly score (median R squared 0.79). The named features were band-energy features, and the alarmed windows had large energy in all bands (band-energy features correlate with a median Spearman rho of 0.88). A threshold on a single feature, total_band_mid, reproduced 73 of 91 training, 26 of 28 tuning and 10 of 15 test alarms of the forest, so on this data the forest behaves largely as an energy-size detector. It also raised 25 alarms the threshold did not, mostly with very large low-band energy; their usefulness could not be judged because no fault is in the data. Explanations describe the model's score, not the condition of the pump."

## 10. References
[3] Ribeiro MT, Singh S, Guestrin C. "Why Should I Trust You?": Explaining the Predictions of Any Classifier. Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, 2016. https://doi.org/10.1145/2939672.2939778 (record checked at Crossref on 2026-12-06: title, authors, year match, no retraction notice; the paper itself was not read for this report)
Also: Gawde et al., named in the Implementation Plan as the LIME reference, not re-read here.

## 11. Reproduce
```
pip install -r research/a1_mechanical/requirements.txt
cd research/a1_mechanical/06_explanations
python 01_explain_alarms.py
python 02_threshold_comparison.py
```
Needs the files from steps 1 and 2 in `data/processed/` (`a1_model_table_v2.csv.gz`, `a1_flagged_v2.csv.gz`). Takes about 2 minutes.
Writes `results/summary.md`, `results/alarm_explanations.csv`, `results/threshold_comparison.md` and `results/threshold_comparison.csv`.
