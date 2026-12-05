# A1 gate replay and amplitude-response method and evidence (step 3)

Version: step 3, run 2026-12-05 on the cleaning v2 model table and the step 2 Isolation Forest (`CLEANING_METHOD.md`, sections 7 to 9; `ISOLATION_FOREST_METHOD.md`)
Status: Exploratory. The only disturbance tested is an artificial, exact amplitude increase. Nothing here shows detection of a real fault, and the proposed acoustic-emission gate could not be tested at all.

## 1. How to read this report

This report follows the same rules as `CLEANING_METHOD.md`. Every choice has one status:

| Status | Meaning |
|---|---|
| A: Supported | Follows from a datasheet, mathematics, the firmware code or a directly reproducible data property. The stated limit of the claim still applies |
| B: Empirical | Observed in this export. It describes this data and has no independent calibration or validation |
| C: Not justified | A chosen number with no adequate evidence |
| D: Declared design choice | A choice made for a stated purpose, written down before the results that depend on it, with a sensitivity analysis. It is not evidence that the choice is correct |

"Alarm" means only that a message passed the gate and scored above the Isolation Forest threshold. It does not mean a fault, a pump state or a pump condition.

## 2. What step 3 asks

The proposal describes a two-tier chain: a cheap Tier 0 gate on acoustic-emission (AE) counts per second decides whether a window is worth a closer look, and Tier 1 (features plus Isolation Forest) judges the windows that pass. Step 3 asks two things with the data we have:
1. Can the proposed Tier 0 gate be replayed on this export? (Answer: no, section 4.)
2. With a substitute gate, how large must a uniform amplitude increase be before the chain alarms?

## 3. Data and inputs

- Same model table and splits as step 2: train 7,839 messages, tune 2,743, test 6,111 (passed messages only).
- Tier 1 is the step 2 Isolation Forest, unchanged: 22 features, scikit-learn defaults, five seeds, mean score, alarm threshold 0.7332 (99th percentile of tune scores).
- Base windows for the amplitude test are test messages only, so none of the thresholds was tuned on them. The test days are still not fully unseen (`CLEANING_METHOD.md`, section 6).

## 4. The proposed AE gate cannot be replayed

Finding (status A for the cause, B for the numbers): the firmware sets the AE threshold to the 95th percentile of the same 1 s window, so about 250 of 5,000 samples always exceed it. The count per second is set by that rule, not by the signal.

| Measure | Value |
|---|---:|
| Main-period messages with an AE count | 42,897 |
| Share with a count from 240 to 250 | 85.0% |
| 1st to 99th percentile of the count | 225 to 250 |

A quantity that is almost constant by construction cannot separate quiet from loud windows. The gate below is therefore a **substitute**, not the proposed gate. A claim about the proposed AE gate cannot be made from this export. It would need an AE quantity that is not tied to a threshold set from the same window. Whether the Pi captures contain one is unknown.

## 5. Method

### 5.1 Substitute Tier 0 gate (status D)

- Quantity: `total_std` = sqrt(std_x² + std_y² + std_z²), the total vibration size of the window in g. It needs no FFT, so it is cheap to compute, like the proposed gate.
- Rule: the window goes to Tier 1 if `total_std` is above a threshold. The threshold comes from the **training messages only**.
- End-to-end alarm = the gate opens AND the Isolation Forest score is above its threshold.

Gate thresholds (total_std, g):

| Rule | Threshold | Reason |
|---|---:|---|
| 99.0th percentile (main) | 0.8919 | Declared choice: sends about the largest 1% of training windows to Tier 1 |
| 95th percentile | 0.3854 | Sensitivity |
| 99.9th percentile | 1.8605 | Sensitivity |
| mean + 3 SD | 0.7081 | The statistic named in the proposal (section 5.2), here applied to total_std. The proposal names it for band-energy thresholds |
| 1.25 × mean | 0.1801 | As above |

The main rule was fixed before the results. The other four are reported only to show how much the answer depends on the rule.

### 5.2 Artificial amplitude increase (status A)

The only disturbance that can be written exactly from the features is a uniform scaling of the AC part of every axis (the signal after the mean is removed) by a factor k. The mean (gravity) stays. For such a signal:
- std × k and total_std × k,
- band energies × k² (energy is a squared magnitude),
- skewness and kurtosis do not change,
- the sorted axis order does not change.

k = 1 means no change and gives the normal false alarm rate. The scales tested are 1.0, 1.1, 1.25, 1.5, 2, 3, 5 and 10.

What it is not: a real fault. Real faults change the signal in other ways (impulses, new frequencies), and those cannot be written exactly from the stored features. Simulating them would require assumptions that this study does not want to make.

## 6. Results

### 6.1 Replay of unmodified messages

"Escalated" is the share of messages the gate sends to Tier 1. "IF alone" is the share the Isolation Forest alone would alarm. "Blocked" is the share of those Isolation Forest alarms that the closed gate keeps from becoming alarms.

| Gate rule | Split | Escalated | IF alone | End-to-end | IF alarms blocked |
|---|---|---:|---:|---:|---:|
| 99.0th (main) | train | 1.0% | 1.16% | 0.41% | 64.8% (59 of 91) |
| 99.0th (main) | tune | 0.3% | 1.02% | 0.22% | 78.6% (22 of 28) |
| 99.0th (main) | test | 0.0% | 0.25% | 0.05% | 80.0% (12 of 15) |
| 95th | train | 5.0% | 1.16% | 1.08% | 6.6% (6 of 91) |
| 95th | tune | 3.5% | 1.02% | 0.95% | 7.1% (2 of 28) |
| 95th | test | 0.9% | 0.25% | 0.23% | 6.7% (1 of 15) |
| 99.9th | train | 0.1% | 1.16% | 0.04% | 96.7% (88 of 91) |
| 99.9th | tune | 0.0% | 1.02% | 0.00% | 100.0% (28 of 28) |
| 99.9th | test | 0.0% | 0.25% | 0.00% | 100.0% (15 of 15) |
| mean + 3 SD | train | 1.8% | 1.16% | 0.66% | 42.9% (39 of 91) |
| mean + 3 SD | tune | 1.2% | 1.02% | 0.62% | 39.3% (11 of 28) |
| mean + 3 SD | test | 0.3% | 0.25% | 0.13% | 46.7% (7 of 15) |
| 1.25 × mean | train | 39.4% | 1.16% | 1.16% | 0.0% (0 of 91) |
| 1.25 × mean | tune | 9.2% | 1.02% | 1.02% | 0.0% (0 of 28) |
| 1.25 × mean | test | 2.0% | 0.25% | 0.25% | 0.0% (0 of 15) |

Readings (status B):
- With the main rule, the gate keeps the Tier 1 workload at 1.0% of training messages, 0.3% of tune messages and 0.0% of test messages (as printed; fewer than 0.05% on the test days).
- At the same time the main rule blocks 64.8% to 80.0% of the alarms the Isolation Forest would raise. These alarms are on windows with a small total vibration size, which the gate does not open. The gate trades alarms for a smaller workload, and in this data it removes most of them.
- Test counts are small: 15 Isolation Forest alarms, 12 of them blocked.
- The share of messages the gate escalates falls from the training days to the test days under every rule (for example 39.4% to 2.0% under 1.25 × mean). The test days are quieter than the training days. A threshold taken from the training days does not carry over unchanged.

### 6.2 Why the response to a louder signal is weak

| Measure | Value |
|---|---:|
| Training total_std: median | 0.160 g |
| Training total_std: 99th percentile | 0.892 g |
| Training total_std: maximum | 2.792 g |
| Training windows with total_std above 0.1 g | 52.8% |
| Test windows outside the very low state: median total_std | 0.0143 g |
| At k = 3, windows beyond the training maximum in any std or energy feature | 0.9% |
| At k = 10, windows beyond the training maximum in any std or energy feature | 5.4% |

The training data already contain windows of every size, from a largest axis std near 0.003 g up to a total_std of 2.8 g. A quiet test window of 0.0143 g, multiplied by 10, becomes 0.143 g, which is close to the training median (0.160 g). For the chain such a window looks like an ordinary training window. A likely reason for the weak response is therefore how wide the training data are, rather than the choice of gate or of Isolation Forest settings. The arithmetic is status A; the explanation is an interpretation (status B) that this step did not test separately. Removing the very low windows from training gave identical results in a quick check made during step 3 (not saved as a result file).

The same arithmetic applies to the gate: at k = 10 the main gate (0.8919 g) opens only when the original window has total_std above 0.08919 g.

### 6.3 Response to the amplitude increase (main gate)

Share of base windows detected. k = 1 is the unmodified false alarm rate.

Test messages **not** in the very low state (n = 2,150):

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

Test messages in the very low state (n = 3,961): the gate opens on 0.0%, the Isolation Forest alarms on 0.0% and the end-to-end alarm rate is 0.0% at every k from 1.0 to 10.0.

Reading (status B):
- Even at ×10, only 3.3% of the quiet-but-not-very-low test windows alarm end to end. The chain is nearly blind to a uniform tenfold increase on these windows.
- The gate and the Isolation Forest each react to a small share of windows. At ×10 the Isolation Forest alone alarms on 3.5% and the chain on 3.3%, so the chain's limit here is the Isolation Forest, not the gate.
- In the very low state nothing alarms at any scale. A window with a largest axis std of 0.0035 g (the median of that state) multiplied by 10 has 0.035 g, which is still inside the range of the training data (training windows reach a largest axis std of at least 0.3 g, section 9.2 of `CLEANING_METHOD.md`).

### 6.4 Sensitivity to the gate rule

End-to-end alarms on test messages outside the very low state:

| Gate rule | k = 1.5 | k = 2.0 | k = 3.0 |
|---|---:|---:|---:|
| 99.0th percentile (main) | 1.0% | 1.3% | 2.6% |
| 95th percentile | 1.8% | 2.2% | 2.7% |
| 99.9th percentile | 0.0% | 0.1% | 1.2% |
| mean + 3 SD | 1.1% | 1.5% | 2.7% |
| 1.25 × mean | 1.8% | 2.2% | 2.7% |

No gate rule changes the conclusion. At k = 3 all rules except the 99.9th percentile rule give 2.6% to 2.7%, which is the Isolation Forest's own limit.

## 7. What the results support

1. The proposed AE gate is not testable on this export, because its quantity is nearly constant by design (status A and B).
2. A gate on total vibration size is possible and cheap, and with a training-based threshold it reduces the Tier 1 workload to a small share of messages.
3. With this gate and this Isolation Forest, a uniform amplitude increase of up to ×10 is detected on only 3.3% of the windows tested. The chain is not sensitive to amplitude alone, because the training data already contain louder windows.

## 8. What the results do not support

- They do not show detection of any real fault. Only one artificial change was tested.
- They do not show that the chain would miss a real fault of that size. A real fault that raises amplitude does so together with changes of shape and frequency, which this test leaves unchanged.
- They do not say anything about the proposed AE gate.
- They do not give uncertainty intervals. Messages 30 seconds apart are strongly related, so the effective number of independent observations is much smaller than the message counts. The counts of Isolation Forest alarms on test days are small (15).
- The gate thresholds come from training days that are louder than the test days. The escalation rates on the test days reflect that.

## 9. Open problems

1. The AE counts-per-second quantity needs an AE feature that does not follow its own threshold. Raw captures from the Pi, if any exist, could provide one.
2. "Normal" is not defined (`ISOLATION_FOREST_METHOD.md`, section 8). A narrower definition changes the response: the regime baselines of `CLEANING_METHOD.md`, section 9.4, detect an increase by a factor of about 2 on one regime, but the factor depends on how the regime is drawn.
3. Only amplitude was tested. Other disturbances need assumptions about what a fault looks like, or labelled fault data, which do not exist here.
4. The gate threshold was taken from training days only and does not carry over to quieter days (section 6.1). Per-day or per-regime thresholds were not tested.
5. The proposal's statistics (mean + 3 SD and 1.25 × mean) were applied to total_std. The proposal names them for band energies. A gate on band energies was not tested.
6. Bandwidth, timing and explanation steps (Tier 2) are not covered by this step.

## 10. Wording for the thesis

The proposed Tier 0 gate on acoustic-emission counts per second could not be evaluated, because the firmware sets the acoustic-emission threshold from the same window, so the count is almost constant (85.0% of messages between 240 and 250). A substitute gate on total vibration size, with a threshold from the training days, was combined with the Isolation Forest and tested by multiplying the vibration part of held-out messages by a known factor. The chain alarmed on 3.3% of such windows at a factor of 10, because the training data already contain windows of that size. This result describes one artificial change and does not show how the system would respond to a real fault.

## References

1. Liu FT, Ting KM, Zhou Z-H. Isolation Forest. 2008 Eighth IEEE International Conference on Data Mining, 2008. https://doi.org/10.1109/ICDM.2008.17 (record checked at Crossref; the paper was not read for this report)

Firmware and code evidence: `firmware/a1fw/` (`src/main.cpp`, `include/a1_features.h`) and `docs/A1_SYSTEM_SPEC.md`, repository main as read on 2026-11-28 and 2026-11-30. Proposal: sections 5.2 and Appendix A (thresholds and gate design).

## 11. Reproduce

From `research/a1_mechanical/03_gate_tests` with the project environment (`scikit-learn>=1.4`):

```
..\..\..\.venv\Scripts\python 01_gate_and_response.py
```

Expected: Isolation Forest threshold 0.7332; main gate threshold 0.8919 g; test replay escalation 0.0%, end-to-end 0.05%; response on test messages outside the very low state 3.3% at ×10. The output is `results/summary.md`. It needs the model table and the flagged table from cleaning v2.
