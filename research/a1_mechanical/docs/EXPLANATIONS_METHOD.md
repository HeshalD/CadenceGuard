# Step 4c: LIME explanations of Isolation Forest alarms (Tier 2, gateway)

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
3. The set of reasons is fairly stable across LIME seeds (Jaccard 0.73). (B)
4. Explaining one alarm is cheap on a computer (0.15 s). (B)

## 6. What the results do not support
1. **The known-cause test is weak.** 80% of all alarms get the same three reasons, so a fixed answer "high-band energy" would also score 42 of 42 and 60 of 60. The test shows LIME is not wrong. It does not show LIME looks at the window. (C)
2. **The order of reasons is not stable.** The same top reason in 8 of 10 seeds for only 25% of windows. Report the set, not "the main reason". (B)
3. **LIME and occlusion disagree** (25% overlap, 14% chance). Which one is closer to the forest is not decided. Occlusion with a median is itself a poor reference when features are correlated (min, mid and max of one band move together). That reason is not tested. (C)
4. The reasons say the high-band energy is far above training windows (97th to 100th percentile). They do not say a fault, a bearing problem or a pump state. The features are signal summaries. (C)
5. Nothing here shows that the explanation helps an operator. No user was asked. (C)
6. Pi timing is not measured. (C)

## 7. Open problems
- Because one feature family dominates every alarm, the Isolation Forest may be acting mostly as a high-band-energy threshold. A direct check (alarms from a single-feature threshold on the same data, compared with the 134 alarms) was not done.
- LIME perturbs each feature separately; real windows have min, mid and max moving together. Perturbed samples may be windows that never occur.
- Quartile bins of heavy-tailed energy features put every large value in one bin. Weights then say "above the top quartile", not how far above.
- No real fault is in the data. Whether the reasons would change for a real fault is unknown.

## 8. Thesis wording (use as written)
"For each Isolation Forest alarm, LIME [3] produced a local linear explanation of the anomaly score (median R squared 0.79). In 80% of the 134 alarms the three named features were the minimum, middle and maximum high-band energies, and in all 15 test alarms the high-band energy was at or above the 97th training percentile. The named features were consistent with a known amplitude change but, because most alarms receive the same explanation, this check does not show that the explanation is specific to each window. Explanations describe the model's score, not the condition of the pump."

## 9. References
[3] Ribeiro, Singh, Guestrin (2016), "Why Should I Trust You?": Explaining the Predictions of Any Classifier, KDD. **DOI not checked in this session. Verify before using.**
Also: Gawde et al., named in the Implementation Plan as the LIME reference, not re-read here.

## 10. Reproduce
```
pip install -r research/a1_mechanical/requirements.txt
cd research/a1_mechanical/06_explanations
python 01_explain_alarms.py
```
Needs the files from steps 1 and 2 in `data/processed/` (`a1_model_table_v2.csv.gz`, `a1_flagged_v2.csv.gz`). Takes about 2 minutes.
Writes `results/summary.md` and `results/alarm_explanations.csv`.
