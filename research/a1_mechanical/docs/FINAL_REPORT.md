# Component A1: offline analysis of the exported mechanical data (final report)

Status labels used in every table: **A** Supported (checked by a test in the repo). **B** Empirical (a measured number on this data only). **C** Not justified (no evidence in the repo). **D** Declared design choice (chosen by us, not derived).

Every number comes from a `results/summary.md` file of steps 1 to 4d or from the processed data. `07_final_report/make_figures.py` redraws all figures from those files.

---

## 1. Summary in plain words

We had one export of the A1 node's 30 s messages, no access to the Pi, no pump on/off log and no fault. So we could not test whether the system finds faults. We could test five other things, and each now has a script, a report and a result:

1. **What the data look like.** Most messages fail at least one check; 16,693 of 42,897 pass the vibration checks (38.9%). (B)
2. **What the Isolation Forest does.** It alarms on 1.2%, 1.0% and 0.2% of train, tune and test messages. On the test days most messages are in a very low vibration state that it never flags. (B)
3. **Whether a gate plus the forest reacts to a known louder signal.** Barely: 3.3% of test windows alarm at ten times the amplitude, because the training data already contain windows that loud. A forest trained on one narrow regime reacts from a factor of 2. (B)
4. **How much traffic the design saves.** Telemetry only is 971 to 980 times smaller than sending every channel continuously. That ratio depends on the baseline chosen: 201 to 203 times against three accelerometer axes, 67 to 68 times against one. (B, estimated, not measured on the wire)
5. **Whether alarms can be explained.** LIME explains the forest's score well locally (median R squared 0.79), but the explanation is not specific to each window: most alarms get the same three features, and a single threshold on one band-energy feature reproduces most of the forest's alarms. (B)

What we cannot say: that the system detects pump faults, that the forest is better than a threshold, how fast it runs on the ESP32, or what the 85.51% accuracy target in the proposal would be on this data (there are no labels).

![Figure 1](figures/fig1_pipeline.png)

**Figure 1. The offline pipeline and the counts at each stage.** Boxes show what each step used; the numbers are read from the step results. The split is by whole local days (train 2 to 18 November, tune 19 to 22 November, test 23 to 27 November 2026). The Tier 0 gate is a substitute on vibration size because the proposed acoustic-emission gate cannot be tested (section 5).

---

## 2. Question, scope and what the data allow

| Item | Statement | Status |
|---|---|---|
| Question | Using only the exported data, how do the proposed A1 tiers (gate, Isolation Forest, explanation) behave, and what can be claimed from that? | D |
| Data | `mech` export, 42,964 messages, main period from 2026-11-02 00:00 UTC+05:30 has 42,897; 67 earlier messages kept but not used | B |
| Not available | Pump on/off log, fault labels, raw 5 minute captures, Pi access, A2 data judged unreliable | B |
| Consequence | "Normal" is not defined by a pump state. The training data are screened and presumed normal. An alarm means "different from the training days" | A |

Wording to avoid in the thesis: "healthy pump", "pump running", "fault detected". None of the data support them.

---

## 3. Data and cleaning (step 1; details in `01_cleaning/CLEANING_METHOD.md`)

![Figure 2](figures/fig2_cleaning.png)

**Figure 2. Vibration checks on the 42,897 main-period messages.** (a) Share of messages failing each check. One message can fail several, so bars do not add up. Dark bars reject a message; light bars only flag it for review. (b) Share of messages that pass all vibration checks, by split, with the number of messages in the split on each bar.

| Result | Value | Status |
|---|---|---|
| Messages failing: missing / repeat of an earlier message / gravity off its 24 h reference | 1.0% / 22.9% / 57.0% | B |
| Review flags (not rejected): spiky / very low vibration / very high vibration | 36.0% / 13.5% / 20.5% | B |
| Passed vibration checks | 16,693 (38.9%): train 7,839, tune 2,743, test 6,111 | B |
| Gravity tolerance (99.5th percentile of quiet training messages, 24 h tracking window) | 0.0042 g | D |
| Sensitivity: passed vibration messages across 9 settings of window and percentile | 14,973 to 17,164 | B |
| Model inputs | 22 vibration features that do not depend on axis order. Temperature, current, AE and microphone are left out | D |

What this supports: the cleaning labels records without changing values, and its counts and sensitivity are reported. What it does not support: that passing means the reading is correct (C). The gravity check follows a slow drift whose cause is unknown, and an apparent rotation of axis values has an unconfirmed cause (both in `CLEANING_METHOD.md`).

---

## 4. Isolation Forest and operating regimes (step 2; `02_isolation_forest/ISOLATION_FOREST_METHOD.md`)

![Figure 3](figures/fig3_daily_alarm_rate.png)

**Figure 3. Alarm rate of the Isolation Forest per local day.** Bars: percent of passed messages that alarm (threshold 0.7332, the 99th percentile of tune scores), coloured by split. Line: share of that day's messages in the very low vibration state (right axis). Days with few messages show large swings (for example 22 November has 30 messages).

| Result | Value | Status |
|---|---|---|
| Model | scikit-learn defaults, 5 seeds, mean score, trained on 7,839 training messages | D |
| Alarm rate train / tune / test | 1.2% / 1.0% / 0.2% (tune is 1% by construction) | B |
| Alarms train / tune / test | 91 / 28 / 15 | B |
| Alarm rate on spiky windows train / tune / test | 7.9% / 8.4% / 5.6% | B |
| Test messages in the very low state | 3,961 of 6,111; alarm rate 0.0% | B |
| Threshold sensitivity (test): 95th / 99th / 99.9th percentile | 1.0% / 0.2% / 0.0% | B |

![Figure 4](figures/fig4_regimes.png)

**Figure 4. Regimes of the sensor readings.** (a) Density of the largest axis standard deviation of training-day messages (main period, not missing, not repeats; 19,667 messages). Dashed lines are the first three valleys, used as regime limits. (b) Passed messages per regime and split. Only R2 has at least 1,000 in both tune and test. Regimes describe sensor readings, not pump states.

| Result | Value | Status |
|---|---|---|
| Limits (from training days only) | 0.0059, 0.0098, 0.0360 g, giving R0 to R3 | D |
| Stability | the first valley is stable; the second moves between 0.0098 and 0.0368 g depending on the smoothing; both kept after seeing this | D |
| Microphone check (not used by any model): share with low spectral centroid in R0 / R1 / R2 / R3 | 97.5% / 0.8% / 1.1% / 23.2% | B |
| R2 baseline alarm rate train / tune / test | 4.60% / 1.04% / 2.74%, threshold 0.5179 | B |
| R2 alarm rate by day | 0.0% to 6.1% on days with 50 or more messages | B |
| Passed messages not covered by any regime baseline | 12,749 of 16,693 (76.4%) | B |

What this supports: the forest has stable, low alarm rates on held-out days and the regime baseline can be built where a regime has enough data. What it does not support: that the regimes are pump states, that the boundary at 0.0098 g is real (the microphone does not separate R1 from R2), or that a low test alarm rate means good performance (most test messages are in the state the forest never flags).

---

## 5. Gate and response to a known amplitude increase (step 3; `03_gate_tests/GATE_TEST_METHOD.md`)

![Figure 5](figures/fig5_amplitude_response.png)

**Figure 5. Response to multiplying the vibration part of every axis by k.** The change is exact for standard deviation and band energies; skewness and kurtosis do not change. It is an artificial disturbance, not a fault. (a) Test windows outside the very low state (n = 2,150): share where the gate opens, where the forest alone alarms, and where the chain alarms. (b) Test windows in regime R2 (n = 1,240): the regime baseline against the all-regime forest of step 2. k = 1 is the unmodified false alarm rate.

| Result | Value | Status |
|---|---|---|
| Proposed AE counts-per-second gate | not testable: 85.0% of messages have a count from 240 to 250 because the firmware sets the AE threshold from the same window | A |
| Substitute gate: total vibration size above the 99th percentile of training | 0.8919 g | D |
| Share of the forest's alarms the gate blocks, train / tune / test | 59 of 91 / 22 of 28 / 12 of 15 | B |
| Chain alarms at k = 3 / k = 10 (test, not very low) | 2.6% / 3.3% (forest alone 2.7% / 3.5%) | B |
| Very low state (n = 3,961) | 0.0% at every k | B |
| Why the response is weak | training total_std has median 0.160 g and maximum 2.792 g, 52.8% of training windows are above 0.1 g, and the test windows outside the very low state have median 0.0143 g | B |
| R2 baseline alarms at k = 1.5 / 2 / 3 | 9.0% / 100% / 100% | B |
| All-regime forest on the same R2 windows | 0.0% at every k | B |

What this supports: a baseline trained on one narrow regime reacts to a factor-of-2 increase, while one forest over all sizes does not. What it does not support: that a real fault looks like an amplitude scaling (C), that the substitute gate is a good gate (C), or that the AE gate in the proposal works (C). The sharp jump from 9.0% to 100% may be because the R2 windows are tightly clustered; that was not tested.

---

## 6. Bandwidth (step 4a; `04_bandwidth/BANDWIDTH_METHOD.md`)

![Figure 6](figures/fig6_bandwidth.png)

**Figure 6. Estimated application-layer MQTT bytes per day on the link to the gateway, full duty (2,880 telemetry messages per day).** Telemetry sizes are rebuilt from the stored values and bounded; raw capture sizes are arithmetic from firmware constants. Nothing was measured on the wire. S3 is a simulation: telemetry sent only when total vibration size is above the 0.8919 g gate, no raw capture, no heartbeat; the point shown is the test days.

| Result | Value | Status |
|---|---|---|
| Telemetry message on the wire | 1,798 to 1,814 B (payload 1,762 to 1,778 B) | B |
| One raw capture (6 channels, 19 messages) | 66,969 B; 288 per day | A (arithmetic from firmware constants) |
| As deployed (S1) / telemetry only (S2) | 24.47 to 24.51 MB per day / 5.18 to 5.23 MB per day; raw captures are 79% of S1 | B |
| Every channel continuously (S4) | 5.07 GB per day | A |
| S4 divided by S2 | 971 to 980 | B |
| Same ratio with a smaller baseline: no microphone / 3 accelerometer axes / 1 axis | 435 to 439 / 201 to 203 / 67 to 68 | B |
| S2 divided by gated telemetry (S3), train / tune / test | 98 to 100 / 340 to 346 / 2,019 to 2,055 | B |
| Cloud diagnostics, 1 Hz, before TLS | 10.97 to 13.56 MB per day | B |

What this supports: the proposed order of magnitude (about 1000 times) is reached only against a baseline that sends all six channels continuously; against an accelerometer-only baseline it is about 200 times. What it does not support: any measured number, the TLS overhead, or the saving of gated telemetry in a real deployment (the gate share on test days is 0.05%, which reflects the very low state).

---

## 7. Model size and operations (step 4b; `05_timing/TIMING_METHOD.md`)

| Result | Value | Status |
|---|---|---|
| Compact forest layout | 8 bytes per tree node | D |
| One forest (100 trees) | about 6,000 to 6,500 nodes, about 48.5 to 52.1 kB; five forests about 252.1 kB | B |
| Deepest leaf | 8 (max_samples 256) | A |
| Comparisons to score one window | 800 per forest, about 4,000 for five | A |
| Compact model against scikit-learn | largest score difference 7.2e-14 | A |
| float32 thresholds | change 0 of 16,693 alarm decisions | B |

What this supports: the five forests fit in about 252 kB and need about 4,000 comparisons per window, so the model is small enough to consider for the ESP32 (8 MB PSRAM, 16 MB flash). What it does not support: any ESP32 latency (C). The timings in `TIMING_METHOD.md` are for a computer running Python. The firmware has no Tier 1 code, and the serial line `[FEAT] pass done in N ms` is not in the export. The proposal's latency target cannot be judged from this repo.

---

## 8. Explanations and the threshold comparison (steps 4c and 4d; `06_explanations/EXPLANATIONS_METHOD.md`)

![Figure 7](figures/fig7_forest_vs_threshold.png)

**Figure 7. Forest alarms against a one-feature threshold.** The rule alarms when a feature is above its 99th percentile on the tune split. (a) For total_band_mid (best of 22 features by overlap on train and tune), windows alarmed by both, by the forest only and by the threshold only. (b) For test, how many of the forest's 15 alarms each feature's threshold also raises (top 12 of 22). Band energy features are dark.

![Figure 8](figures/fig8_lime.png)

**Figure 8. Why "high band" is not a specific explanation.** (a) Spearman correlation between the nine band-energy features over all passed windows. (b) Share of the 134 alarms (train 91, tune 28, test 15) for which LIME names each feature among its top three reasons.

| Result | Value | Status |
|---|---|---|
| LIME local fit (R squared), 134 alarms | median 0.79, 10th to 90th percentile 0.78 to 0.80 | B |
| Alarms whose three reasons are exactly high-band min, mid and max | 80% | B |
| Stability over 10 LIME seeds (40 alarms): reason-set overlap / same top reason in at least 8 of 10 seeds | 0.73 / 25% of windows | B |
| Known cause (x3 and x10 scaling): all three reasons are changed features | 42 of 42 and 60 of 60; chance 36.4% | B |
| Agreement with occlusion, top 3 overlap | 25% (chance 14%) | B |
| Forest alarms reproduced by a threshold on total_band_mid, train / tune / test | 73 of 91 / 26 of 28 / 10 of 15 | B |
| Forest only / threshold only, train / tune / test | 18 / 2 / 5 and 7 / 2 / 1 | B |
| Overlap on test for the 13 energy rules / for skewness and kurtosis rules | 7 to 12 of 15 / 0 to 3 of 15 | B |
| Correlation among the nine band energies | median 0.88, range 0.80 to 0.96 | B |
| Forest alarms above the tune 99th percentile in all three band totals | 40% | B |
| Time to explain one alarm (cloud test computer) | median 0.15 s | B |

What this supports: on this data the forest behaves largely as a "large band energy" detector, and LIME's local model follows it well. It also raises 25 windows the mid-band threshold misses, mostly with very large low-band energy. What it does not support: that "high band" is a finding (all bands rise together), that the forest is better or worse than a threshold, that explanations help an operator, or any Pi timing (C).

---

## 9. What can and cannot be claimed in the thesis

| You can claim | Because | Status |
|---|---|---|
| The export was screened by stated rules, with counts and sensitivity | section 3 | B |
| An Isolation Forest fitted on screened training days alarms on about 1% of tune days and 0.2% of test days at a threshold set on tune | section 4 | B |
| A single forest over all vibration sizes barely reacts to a 10 times louder window, while a forest trained on one regime reacts from a factor of 2 | section 5 | B |
| Telemetry-only traffic is 971 to 980 times smaller than all channels continuously, and about 200 times smaller than three accelerometer axes (estimates) | section 6 | B |
| The five forests need about 252 kB and about 4,000 comparisons per window | section 7 | A and B |
| LIME explains the forest's score locally, but the explanation is not specific to each window | section 8 | B |

| You must not claim | Why |
|---|---|
| The system detects pump faults, or the forest "finds anomalies in the pump" | No fault, label or pump state in the data (C) |
| Accuracy such as 85.51% | No labels (C) |
| A latency in milliseconds on the ESP32 | Not measured; the firmware has no Tier 1 (C) |
| The AE gate works | Its input is almost constant (A) |
| Regimes are pump states, or R2 is "normal running" | No pump log (C) |
| Bandwidth numbers were measured | They are estimates from stored values and firmware constants (B) |
| Explanations point to a physical cause | The features are signal summaries (C) |

---

## 10. Choices made after looking at the data (declared, status D)

| Choice | Value |
|---|---|
| Main period start | 2026-11-02 00:00 UTC+05:30 |
| Split | whole local days in time order, 60% / 20% / 20% |
| Gravity check | 24 h window, 99.5th percentile of quiet training messages, minimum 30 reference messages |
| Review levels | very low if largest std below 0.005 g, very high above 1.0 g, spiky if kurtosis above 50 |
| Isolation Forest | scikit-learn defaults, 5 seeds, mean score, threshold = 99th percentile of tune scores |
| Regimes | three limits from the first three valleys on training days, after seeing that the second valley is unstable; R2 is modelled only if tune and test each have at least 1,000 messages |
| Gate | 99th percentile of training total_std, a substitute for the AE gate |
| LIME | library defaults, 5,000 samples, top 3 positive weights as "reasons", seed 0 |

One correction history is kept in `CLEANING_METHOD.md`: the first version of the regime limits used all days, including test days. It was replaced by limits from training days only.

---

## 11. Open problems, ranked, with what would close each

| # | Problem | What closes it | Needs |
|---|---|---|---|
| 1 | "Normal" is not defined; regimes and the very low state have no physical meaning | A pump on/off log for 2 to 27 November, or a site observation | NWSDB site staff |
| 2 | Raw 5 minute captures are not in the export, so the axis rotation, the gravity drift and the AE behaviour cannot be checked | A copy of the captures from the Pi | Pi access |
| 3 | ESP32 cost of the feature pass and of scoring is not known; the firmware has no Tier 1 | Serial capture of the `[FEAT] pass done in N ms` lines, and a small on-device scoring test with the exported forests | Node on a bench |
| 4 | No real fault, so detection cannot be shown | A controlled test (for example a known imbalance or loose mount) with labels | Bench rig or supervisor-approved site test |
| 5 | The forest's extra value over a threshold is not shown (25 forest-only alarms of unknown use) | Labelled data from item 4 | Item 4 |
| 6 | A2 data were judged unreliable and were not used | A data check with the A2 owner | A2 owner |
| 7 | Supervisor approval of the offline scope | Written confirmation | Dr. Kapila Dissanayaka and Mr. Amila Alexander |

---

## 12. How to reproduce everything

Run from `research/a1_mechanical/`, with `data/a1_mech.csv.gz` in place and `pip install -r requirements.txt` done (pandas, numpy, scikit-learn, lime; matplotlib and scipy for the figures).

| Step | Folder | Run, in this order |
|---|---|---|
| 1 | `01_cleaning` | `01_prepare.py`, `04_flag_v2.py`, `05_summarise_v2.py`, `06_model_table_v2.py` (the older `02_flag.py` and `03_summarise.py` give version 1) |
| 2 | `02_isolation_forest` | `01_train_and_score.py`, `02_regime_baselines.py` |
| 3 | `03_gate_tests` | `01_gate_and_response.py` |
| 4a | `04_bandwidth` | `01_message_sizes.py` |
| 4b | `05_timing` | `01_timing_and_model_size.py` |
| 4c, 4d | `06_explanations` | `01_explain_alarms.py`, `02_threshold_comparison.py` |
| 5 | `07_final_report` | `make_figures.py` (needs the results above and the processed data) |

Each step writes `results/summary.md` next to its script. Seeds are fixed (0 to 4 for the forests, 0 for LIME and for the stability subset). Library versions are written into each summary.

---

## References

1. Liu FT, Ting KM, Zhou Z-H. Isolation Forest. 2008 Eighth IEEE International Conference on Data Mining, 2008. https://doi.org/10.1109/ICDM.2008.17 (record checked at Crossref on 2026-12-06; the paper itself was not read for this report)
2. Ribeiro MT, Singh S, Guestrin C. "Why Should I Trust You?": Explaining the Predictions of Any Classifier. Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining, 2016. https://doi.org/10.1145/2939672.2939778 (record checked at Crossref on 2026-12-06; the paper itself was not read for this report)
3. scikit-learn documentation, `sklearn.ensemble.IsolationForest`. https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html (not re-read for this report)

Firmware and specification evidence: `firmware/a1fw/` and `docs/A1_SYSTEM_SPEC.md` of the repository, read on 2026-11-28 and 2026-11-30 and again for steps 4a and 4b. Project documents: the A1 Implementation Plan and the Proposal Report.
