# A1 Data cleaning method and evidence

Version: rules v1 (reviewed 2026-11-30), rules v2 (implemented and run 2026-12-03) and regimes (section 9.4, run 2026-12-05, limits from training days only)
Status: Exploratory. v2 is the rule set used for step 2. It still has open problems (section 10), and passing it does not make the data validated.

## 1. How to read this report

Cleaning here means labelling. No sensor value is changed and no message is deleted.

Not every limit has a scientific justification. Several were chosen while exploring the data. This report does not present those as established facts. Each item has one status:

| Status | Meaning |
|---|---|
| A: Supported | Follows from a datasheet, mathematics, the firmware code or a directly reproducible data property. The stated limit of the claim still applies |
| B: Empirical | Observed in this export. It describes this data and has no independent calibration or validation |
| C: Not justified | A chosen number with no adequate evidence. It must be replaced, removed from rejection, or kept only as a declared design choice with a sensitivity analysis |
| D: Declared design choice | A choice made for a stated purpose, written down before the results that depend on it, with a sensitivity analysis. It is not evidence that the choice is correct |

"Passed" means only that the checks found no problem. It does not mean accurate, pump running or pump healthy.

v1 sections (3 to 6) are kept as the record of the first attempt. v2 is described in sections 7 to 9.

## 2. Data and processing

- InfluxDB measurement `mech`; one node, one pump ID (`test`).
- 2,299,862 values, forming 42,964 messages with 54 fields.
- Readings span 2026-10-16 to 2026-11-27 (UTC).
- SHA-256 of the export: `781a3eed7d0e7728597a0d0f378847d59290bfcd68953496cac5793a800f4d88`

`01_prepare.py` checks the hash and stops on non-numeric values, duplicate (time, field) pairs, another measurement, or multiple pumps or nodes.

Messages are formed by identical timestamp. Whether the stored time is the device time or the server arrival time has not been verified.

### Main period

Both versions start at 2026-11-02 00:00 (UTC+05:30), leaving 42,897 messages. The 67 earlier ones are kept but not used.

Status: B / project scope choice. Longer collection starts on 2 November. Daily median `current_mean_raw` was about 1839-1859 on 16-20 October and about 1224-1298 afterwards. This shows a difference, not its cause. The excluded messages include 31 from 19-20 October, after the stated field collection start of 19 October. A site log or supervisor-approved protocol is needed to justify the boundary.

## 3. Temperature checks (v1 and v2 are the same; main period, n = 42,897)

| Check | Flagged | Status |
|---|---:|---|
| Value missing | 2,176 | A: there is no value to use |
| <= -54 C, >= 124 C, or exactly 85 C | 11 | See 3.1 |
| < 10 C or > 80 C | 4,859 | C |
| > 5 C from previous 10-minute median (at least 5 values) | 2,412 | C |

Total rejected: 9,447. Passed: 33,450 (78.0%). All 11 sensor-limit flags fall within the 4,859 outside-range flags.

### 3.1 Sensor limits

The manufacturer states a measuring range of -55 to +125 C, a power-on register value of +85 C, and an error of +/-0.5 C from -10 to +85 C, +/-1 C from -30 to +100 C and +/-2 C over the full range [1].

85 C is supported as a reason for suspicion. It is also a valid temperature, so the value alone does not prove a reset.

The 1 C margins that give -54 and 124 are C: not justified. Values inside the specified range are not invalid because of the sensor range alone.

### 3.2 The 10-80 C range

Status: C. No pump surface specification or site reference measurement supports either limit.

For context only: reports citing the Department of Meteorology give Badulla morning minima of 14.4 to 15.2 C on some January 2026 days [2][3]. These are not November values, not a record of the lowest possible value, and not measurements at the pump. They do not establish 10 C or any other cut-off.

| Candidate minimum | Messages below it |
|---|---:|
| 5 C | 2,788 |
| 10 C | 4,856 |
| 15 C | 8,285 |

Three further messages are above 80 C. The result depends strongly on the chosen minimum.

### 3.3 The 5 C jump rule

Status: C for the 5 C limit, the 10-minute window and the 5-value minimum. No sensor thermal response test or site measurement supports them. DS18B20 accuracy [1] does not define how fast the mounted object can change temperature.

The check uses earlier values only. Values failing the range checks are left out of the median. With fewer than 5 earlier values it does not run. It can reject real changes and miss errors.

A published alternative for labelling outliers is the modified z-score, M = 0.6745 (x - median) / MAD, where MAD is the median absolute deviation. Iglewicz and Hoaglin recommend labelling |M| > 3.5 as a potential outlier [4]. NIST advises against simply deleting an outlier that has not been shown to be bad [4]. This method does not by itself justify a window length, was not designed specifically for this time series, and has not been tested here. It also needs handling for MAD = 0.

### 3.4 Failure the rules cannot see

In the repository firmware, `tempTask` updates `lastTempC` only when the reading is not `DEVICE_DISCONNECTED_C`. After a failed read, the previous value is kept. A published temperature can therefore be old without any flag. It has not been confirmed that the deployed ESP32 runs this code version. CRC handling inside the temperature library was not audited.

Conclusion: temperature has no validated cleaning method yet. It is left out of the model inputs in v2.

## 4. Vibration checks in v1 (main period)

Each message summarises 1.5 s at a configured 1000 Hz (1,500 samples per axis).

| Check (v1) | Flagged | Status |
|---|---:|---|
| Any of 42 features missing | 429 | A for requiring a complete set (the requirement itself is a design choice) |
| All 42 features repeat | 11,547 | A for detecting repeats; see 4.1 |
| Maximum axis kurtosis > 50 | 15,461 | C |
| Gravity magnitude outside 0.75-0.92 g | 14,620 | B for the stable cluster; C for the two edges |
| Review: largest axis std < 0.005 g | 5,788 | C |
| Review: largest axis std > 1.0 g | 8,798 | C |

Flags overlap. v1 passed: 15,277 (35.6%). Review labels do not reject.

### 4.1 Repeated feature sets

Evidence from this export:

- The 11,547 flagged messages form 1,735 groups. 9,812 messages are identical in all 42 features to the message immediately before. This equals 11,547 - 1,735, so each group is one consecutive run.
- The largest run has 5,317 messages.
- Of the 9,812 repeats, 1,731 also repeat all AE, microphone and current features. In the other 8,081, the accelerometer repeats exactly while those other features are not all repeated.

Code evidence: `popLatest` reads the newest samples without removing them. If accelerometer samples stop arriving while the buffer remains full, the same window can be processed again. The 8,081 cases fit this mechanism. For the 1,731 whole repeats, resending one calculated feature set is a possible explanation because feature and message timers are separate. Neither cause has been reproduced on hardware.

Independent 1,500-sample windows with sensor noise are not expected to give 42 identical summary values. This is an engineering argument; no probability has been calculated.

Limitation: v1 also rejects the first message of each run, which may be a valid calculation. v2 keeps it (section 7.2).

### 4.2 Kurtosis limit of 50

The export holds excess kurtosis (about 0 for Gaussian noise). Kurtosis is large for impulsive signals, including those produced by bearing faults [5]. A summary of Dyer and Stewart's bearing study reports that kurtosis rises early in damage [6]. That study's "above 3" uses the non-excess scale. Only the summary was consulted; read the original paper before citing it in the final report.

Mathematics: one non-zero sample among 1,500 otherwise equal samples gives excess kurtosis of about 1,495. The largest value seen is about 1,495. This shows that extreme values are consistent with a single dominating sample. It does not prove that, and it does not justify 50. The histogram of the largest axis kurtosis, using coarse bins, also showed no clear empty gap near 50.

Conclusion: rejecting on kurtosis can remove the signal the project aims to detect. v2 makes it review-only.

### 4.3 Gravity magnitude

Magnitude = sqrt(mean_x^2 + mean_y^2 + mean_z^2). A still, calibrated accelerometer reads about 1 g.

Observed (B): among 11,200 quiet messages (not repeated, not spike-flagged, largest std < 0.05 g, any gravity value), the 1st to 99th percentile of magnitude is 0.8298 to 0.8372 g. The selection limit 0.05 g is itself an analysis choice.

Datasheet: typical initial zero-g tolerance is +/-50 mg (X, Y) and +/-80 mg (Z); typical change with temperature is +/-35 mg (X, Y) and +/-60 mg (Z); sensitivity tolerance is +/-3% [7].

For gravity on Z, subtracting sensitivity and initial offset gives about 0.89 g. Also subtracting the full temperature figure gives about 0.83 g. These are typical figures over stated conditions, not guaranteed limits for this module. They neither validate nor rule out 0.835 g.

Only 3 of 18,722 non-repeated, non-spike messages lie within 0.89-1.11 g.

Conclusion: there is no calibration record. 0.75-0.92 g surrounds the observed cluster, but the edges are not derived from it by a defined statistical method. Never describe this as a calibrated or datasheet limit. The firmware has its own 0.5-1.6 g batch check; that is a different test.

### 4.4 Axis values change places

Quiet, non-repeated, non-spike messages, grouped by the axis with the largest absolute mean (median values, g):

| Gravity appears on | Messages | Mean X | Mean Y | Mean Z |
|---|---:|---:|---:|---:|
| Z | 10,594 | -0.058 | -0.016 | 0.832 |
| X | 309 | 0.834 | -0.058 | -0.017 |
| Y | 297 | -0.017 | 0.834 | -0.058 |

The three values are cyclically rotated. The dominant axis changes 785 times between quiet messages less than 35 s apart.

Test. Swapping axis labels cannot change S = mean_x + mean_y + mean_z, or P = rms_x^2 + rms_y^2 + rms_z^2. Baseline (Z group passing gravity): S = 0.758, P = 0.697. Of the 606 X and Y group messages, 99.8% match both within 0.02. The tolerance is an analysis choice. Selection by low variation and gravity magnitude partly constrains P; it does not force S or the individual values to match.

Interpretation (hypothesis): each accelerometer sample is 6 bytes (2 per axis). Reading the sensor's queue 2 or 4 bytes out of step would rotate the axes like this. Physical movement is a poor explanation for repeated changes between near-identical orientations, but there is no site observation. The export cannot show which labelling is physically correct; the Z group is only the most common. A magnitude check cannot detect rotation because magnitude does not change.

Effect: all 606 pass v1, so per-axis features in the passed data cannot be trusted as labelled. The check above only finds rotation in quiet windows. The number among other windows is unknown.

What this does not explain. Of 7,610 non-repeated messages with gravity outside the v1 range, only 21.1% keep S within 0.02. Rotation, or a mixture of rotations, would keep S. So this simple explanation does not account for most of them. Real changes can also alter these statistics, and the cause remains unknown.

## 5. Other channels

| Channel | Treatment | Evidence |
|---|---|---|
| AE count | No quality check; left out of the model | A: the repository code sets the threshold to the 95th percentile of the same window. About 5% of 5,000 samples (about 250 in 1 s) then exceed it, apart from ties. The count is therefore not a useful measure against a baseline |
| AE bands | No quality check; left out of the model | Not validated |
| Current | No quality check; left out of the model | Not validated. Values are raw ADC counts, not amperes. The median AC part is almost the same in the very low vibration state and elsewhere (section 9.3), so it is not shown to respond to the pump |
| Microphone | No quality check; left out of the model | Not validated |

## 6. How much v1 depends on its limits

Messages passing vibration under v1, other rules unchanged:

| Kurtosis limit | Gravity 0.80-0.87 | 0.75-0.92 | 0.65-1.02 |
|---:|---:|---:|---:|
| 20 | 14,485 | 14,725 | 15,424 |
| 50 | 14,824 | 15,277 | 16,214 |
| 100 | 15,553 | 16,318 | 17,678 |

This measures sensitivity over the tested settings only. A stable count does not show that the right messages were kept.

Also unresolved:

- 5,270 of the 15,277 v1-passed messages (34.5%) have very low variation. The pump state is unknown (section 9.3).
- Limits were chosen after viewing the whole export, including periods later used for testing. A test split is therefore not fully unseen and must be reported that way.
- There are no fault labels and no pump on/off log. "Healthy" cannot be verified from this export. Describe training data as screened, presumed normal.

## 7. Rules v2

Implemented in `01_cleaning/04_flag_v2.py`, `05_summarise_v2.py` and `06_model_table_v2.py`, with settings in `settings_v2.json`. v1 files are unchanged. Counts were reproduced on a second machine. v2 changes the v1 rules in the five ways below.

### 7.1 Kurtosis is review-only (v2 change 1)

A window with maximum axis kurtosis above 50 is labelled `vib_review_spike` and is not rejected on that alone. Reason: rejecting on kurtosis could remove the signal the project aims to detect (4.2).

Status: D. The value 50 is now only a label threshold. Open problem: a single huge sample (excess kurtosis near 1,495) looks more like a read error than a bearing fault, which gives repeated impulses. 1,674 passed messages are flagged spiky and this has not been separated (section 10).

### 7.2 Repeats reject later copies only (change 2)

A message is a repeat if an earlier message has exactly the same 42 accelerometer features. The first copy is kept. Only earlier messages are used, and the script checks that messages are in time order.

Status: A for the existence of repeats (4.1); D for keeping the first copy. 9,812 messages are rejected as repeats and 1,735 first copies are kept. A first copy can itself be stale if the buffer stopped updating just after it. Nothing in the export decides this.

### 7.3 Features that do not depend on axis order (change 3)

For each per-axis feature, the three axis values are sorted (smallest, middle, largest). Four totals add the three axes (total std from the sum of variances, and the three total band energies). There are 22 features.

- Used: std, skewness, kurtosis and the three band energies. Status A for the order-independence (sorting gives the same result for any axis order); `06_model_table_v2.py` tests this by swapping the axis columns of 500 rows.
- Left out: mean, rms, rss, ss, shape factor, impulse factor and crest factor. Status A from the firmware code (`a1_features.h`): these are computed from the raw signal, which still contains gravity (about 0.83 g on one axis). Gravity depends on how the sensor is mounted and drifts over the weeks (9.1), not on the pump. In passed messages the median shape factor is about 1.0 to 1.09, which shows gravity dominates it. Variance only repeats std.
- Std, skewness and kurtosis use the signal after the mean is subtracted. The band energies use a mean-removed signal.

Limit: only the sums S and P were checked for rotation (4.4). Whether the other features of a rotated window behave as a pure relabelling is untested, and mixed windows are unchecked.

### 7.4 Gravity check that follows slow drift (change 4)

First attempt, rejected. A fixed range was calculated from the training days only (quiet messages, 0.5th to 99.5th percentile: 0.8284 to 0.8366 g). It rejected 1,664 of 5,946 quiet test messages (28.0%), against 1.0% of quiet training messages, because gravity drifts (9.1). It was replaced.

Rule used. A message passes the gravity check if its gravity magnitude is within 0.0042 g of the median gravity of quiet reference messages in the previous 24 hours.

- Reference messages: not missing, not repeats, largest axis std below 0.05 g.
- Only earlier messages are used. Removing all later messages leaves the earlier tracked values unchanged (checked on the first 30,000 messages).
- At least 30 reference messages must be in the window. Otherwise the message has no reference and is rejected.
- The distance 0.0042 g is the 99.5th percentile of the gaps between gravity and the tracked median over 3,604 training reference messages (training days only).

Status. The idea that a still sensor reads a constant gravity magnitude is A (4.3), assuming the sensor does not move, which has no site confirmation. The parameters are D: quiet cut-off 0.05 g, window 24 h, minimum 30 messages and percentile 99.5. The 0.05 g cut-off was chosen after seeing that gravity spread widens above it (9.2).

Limits:
- The rule cannot tell drift from a sensor fault that develops slowly.
- Reference messages are quiet windows, so their low rejection (3.0% train, 0.0% tune, 0.5% test) is not independent validation.
- 6,022 messages have no reference. Most are on 2 to 4 November (5,495), where nearly all messages are repeats or missing; only 516 would otherwise not be rejected by the missing and repeat checks.

### 7.5 Model inputs (change 5)

Vibration only. Temperature (3.4), AE count (5), AE bands, current and microphone are left out because they are unvalidated (section 5). Microphone and AE bands may be tested later as a separate comparison.

### 7.6 Train, tune and test split

Whole local days in time order. With D = 22 days that have at least one message: train = first floor(0.6 x 22) = 13 days (2 to 18 November), tune = next floor(0.2 x 22) = 4 days (19 to 22 November), test = the remaining 5 days (23 to 27 November). There are no messages 14 to 17 November.

Status: D. The 60/20/20 rule was fixed before any model result and is not changed after seeing results. Because the cleaning limits were chosen after viewing the whole export (section 6), the test days are not fully unseen.

## 8. Results of v2 (main period)

| | v1 | v2 |
|---|---:|---:|
| Passed vibration | 15,277 | 16,693 |
| Passed temperature | 33,450 | 33,450 (not a model input) |
| Passed both | 10,556 | 11,524 |

Of the passed vibration messages, 2,361 are new in v2 and 945 passed v1 but not v2. v2 passes about the same number as v1, but not the same messages.

| Split | Messages | Passed vibration | Share | Passed, very low state | Passed, other |
|---|---:|---:|---:|---:|---:|
| Train (2 to 18 Nov) | 27,235 | 7,839 | 28.8% | 1,538 | 6,301 |
| Tune (19 to 22 Nov) | 7,371 | 2,743 | 37.2% | 12 | 2,731 |
| Test (23 to 27 Nov) | 8,291 | 6,111 | 73.7% | 3,961 | 2,150 |

"Very low state" means largest axis std below 0.005 g (9.3).

Sensitivity of the gravity check (main-period messages that are not missing, not repeats and pass the check):

| Window | Percentile | Distance (g) | Passed |
|---|---:|---:|---:|
| 12 h | 99.0 | 0.0036 | 14,973 |
| 12 h | 99.5 | 0.0043 | 15,275 |
| 12 h | 99.9 | 0.0055 | 15,685 |
| 24 h | 99.0 | 0.0038 | 16,492 |
| **24 h (used)** | **99.5** | **0.0042** | **16,693** |
| 24 h | 99.9 | 0.0055 | 17,164 |
| 48 h | 99.0 | 0.0041 | 16,729 |
| 48 h | 99.5 | 0.0044 | 16,863 |
| 48 h | 99.9 | 0.0050 | 17,083 |

The pass count moves between 14,973 and 17,164 over these settings. This does not show that the right messages were kept.

## 9. Findings from checking v2 (status B)

These come from `appendix_v2.py` (Appendix B). They describe this export only.

### 9.1 Gravity drifts slowly

Median gravity magnitude of quiet messages, days with at least 100 quiet messages (g):

| Day (Nov) | 5 | 9 | 13 | 19 | 21 | 24 | 26 | 27 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Median | 0.8324 | 0.8311 | 0.8306 | 0.8311 | 0.8340 | 0.8356 | 0.8366 | 0.8366 |

- The change is about 0.004 g (0.5%) over three weeks. It appears in both the very low state and the other quiet messages (appendix output).
- Temperature is not supported as the cause. The correlation of daily medians with daily median temperature is -0.62 over 18 days, but within a day it is 0.073, although the temperature readings spread by about 12 C within a day (median 5th to 95th percentile range). The temperature channel is unvalidated (3.4) and measures a probe, not the accelerometer, so this does not rule out a sensor temperature effect.
- The datasheet's typical temperature change is +/-35 to 60 mg [7]. The observed 4 mg is smaller, so the datasheet does not exclude it either.
- The cause is unknown.

### 9.2 Gravity falls as vibration rises

Non-repeated messages with a tracked reference, by largest axis std:

| Largest std (g) | Messages | Median gravity (g) | Failed the gravity check |
|---|---:|---:|---:|
| 0 to 0.005 | 5,521 | 0.836 | 0.2% |
| 0.005 to 0.02 | 5,990 | 0.834 | 0.0% |
| 0.02 to 0.05 | 442 | 0.831 | 1.6% |
| 0.05 to 0.1 | 1,028 | 0.827 | 79.0% |
| 0.1 to 0.3 | 6,587 | 0.830 | 39.5% |
| 0.3 to 1 | 9,633 | 0.725 | 94.5% |
| above 1 | 2,939 | 0.583 | 99.0% |

The three bins below 0.05 g are the reference group, so their low failure rate is expected.

There are 12,826 windows with std above 0.3 g, on all 20 days that have non-repeated messages. 68.4% of them are flagged spiky, against 21.0% of the others.

Interpretation (hypothesis, not tested): zero-mean vibration should not pull the average acceleration away from gravity, so windows like these may be corrupted rather than truly vibrating. Raw waveforms are needed to check this.

### 9.3 A very low vibration state

- 5,525 non-repeated windows have largest std between 0.00312 and 0.00466 g (median 0.00351), a very narrow range. This is what a sensor measuring only its own noise would show. This is an inference.
- Share of non-repeated messages in this state by day: 0 to 3% on most days, 4% to 19% on 8 to 12 November, 33% on 25 November, 88% on 26 November and 86% on 27 November.
- Median microphone spectral centroid: 426 Hz in this state, 1,907 Hz otherwise.
- Median AC current (raw counts): 108.6 in this state, 107.4 otherwise.

Two explanations fit and the data cannot separate them: the pump was not running, or the current channel does not respond to the pump. There is no pump log, so the pump state is unknown. This weakens the earlier remark that the current channel showed no off state.

The state is present in training: 1,538 passed training messages (19.6%) are in it.

### 9.4 Vibration regimes and a baseline for one regime (step 2b)

Status: D (declared design choice, with a sensitivity analysis). Script: `research/a1_mechanical/02_isolation_forest/02_regime_baselines.py`. Output: `results/regimes_summary.md` in the same folder.

Why: sections 9.2 and 9.3 show that the passed data contain very different vibration levels. A single model of "normal" over all of them did not respond to a uniform increase in vibration amplitude (step 3: 3.3% alarms at x10 outside the very low state, 0.0% inside it). The regimes are an attempt to define normal separately for each level, using only the data already collected.

Method:
1. Take main-period messages that are not missing and not repeats, from the **training days only** (19,667 of 32,656).
2. Compute the density of log10(largest axis std) with a Gaussian kernel and Scott's rule for the bandwidth.
3. Use the first three density valleys as the limits: 0.0059 g, 0.0098 g and 0.0360 g. Later valleys (0.2661 g, 1.4178 g) are not used, so the loud range stays one group (design choice).
4. R0: below 0.0059 g. R1: 0.0059 to 0.0098 g. R2: 0.0098 to 0.0360 g. R3: above 0.0360 g.

The regimes describe sensor readings. They are not pump states: no pump log exists.

History of this step (kept as a record). The first version took the limits from all 32,656 main-period messages, test days included. That let test-day data shape the limits, so it was replaced. The first version gave two limits, 0.0060 g and 0.0340 g, and a baseline for the range between them. Re-deriving the limits from training days only gave the same first limit (0.0059 g against 0.0060 g) but a different second limit (0.0098 g against 0.0340 g); the old second limit appears as the third valley (0.0360 g). Neither boundary can be dropped without a reason, so both are kept and the step now has four regimes. This choice was made after seeing the instability, and is declared as such.

Sensitivity of the first valleys to the kernel bandwidth (decades of log10 std), training days only:

| Bandwidth | Valley 1 (g) | Valley 2 (g) | Valley 3 (g) |
|---|---:|---:|---:|
| Scott's rule (used) | 0.0059 | 0.0098 | 0.0360 |
| 0.05 | 0.0052 | 0.0104 | 0.0306 |
| 0.08 | 0.0054 | 0.0106 | 0.0335 |
| 0.12 | 0.0061 | 0.0368 | 0.2607 |

The first limit is stable across bandwidths (0.0052 to 0.0061 g) and across the data used (0.0053 to 0.0060 g). Between 0.006 g and 0.04 g the density has two shallow valleys, near 0.01 g and near 0.035 g, and whether the second or the third valley is found depends on the bandwidth and the data. The limits at 0.0098 g and 0.0360 g are therefore choices, not measured boundaries.

Independent check (not used by any model): the microphone spectral centroid, split by Otsu's method at 1,220 Hz. All main-period messages are used for this check, because it does not define a limit.

| Regime | Messages | Share with a low centroid |
|---|---:|---:|
| R0 | 5,534 | 97.5% |
| R1 | 2,368 | 0.8% |
| R2 | 3,988 | 1.1% |
| R3 | 20,766 | 23.2% |

The microphone separates R0 (97.5%) from the band between 0.0059 g and 0.0360 g (about 1%). It does not separate R1 from R2 (0.8% and 1.1%), so it gives no support for the limit at 0.0098 g. R3 is mixed (23.2%), so the microphone does not confirm R3 as one homogeneous group.

Passed messages by regime and split (train, tune and test as in section 7.6):

| Regime | Train | Tune | Test | Baseline model? |
|---|---:|---:|---:|---|
| R0 | 1,542 | 12 | 3,966 | no |
| R1 | 674 | 950 | 672 | no |
| R2 | 1,261 | 1,443 | 1,240 | yes |
| R3 | 4,362 | 338 | 233 | no |

Rule: a regime gets its own baseline only with at least 1,000 passed messages in both tune and test. Only R2 qualifies. R1 is just below the rule in tune and test, R0 has almost no tune data, and R3 has almost no test data, so these cannot be evaluated on held-out days. The tune and test counts decide which regimes are modelled; the distributions of those days do not enter the limits.

Median largest axis std of passed messages (g): R0 0.0035, 0.0036, 0.0035 (train, tune, test); R1 0.0076, 0.0087, 0.0083; R2 0.0160, 0.0119, 0.0121; R3 0.1438, 0.2153, 0.1707.

Regime changes: 7,126 of 32,650 consecutive message pairs (gap up to 35 s) change regime (21.83%). The regimes are not stable states over time.

Baseline for R2 (Isolation Forest as in step 2, same settings, trained on R2 training messages only; threshold = 99th percentile of R2 tune scores = 0.5179):

| Group | Messages | Alarm rate |
|---|---:|---:|
| train | 1,261 | 4.60% |
| tune | 1,443 | 1.04% |
| test | 1,240 | 2.74% |

The tune rate is about 1% by construction. The test rate is 2.74%. The training rate (4.60%) is higher than the target, so R2 training windows score higher than R2 tune windows. Per-day alarm rates for days with at least 50 R2 messages range from 0.0% to 6.1% (train days 5.9%, 6.0%, 6.1%, 3.8%, 0.0%; tune days 6.0%, 0.5%, 0.6%; test days 24 and 25 November 2.0% and 1.8%). The cause of the day-to-day variation was not tested. Almost all R2 test messages (1,229 of 1,240) come from two days, 24 and 25 November.

Response to a uniform increase of the AC part of every axis (the only exactly defined disturbance, as in step 3), on R2 test messages (n = 1,240):

| k | R2 baseline alarms | Left R2 (above upper limit) | Step 2 model, same messages |
|---:|---:|---:|---:|
| 1.0 | 2.7% | 0.0% | 0.0% |
| 1.25 | 2.7% | 1.5% | 0.0% |
| 1.5 | 9.0% | 1.9% | 0.0% |
| 2.0 | 100.0% | 2.6% | 0.0% |
| 3.0 | 100.0% | 53.2% | 0.0% |
| 5.0 | 100.0% | 100.0% | 0.0% |
| 10.0 | 100.0% | 100.0% | 0.0% |

What this supports: with a narrow definition of normal, an increase of 2 times is detected on this data, and the all-regime model does not detect it. The alarm at k = 2 comes from the model inside R2 (only 2.6% of messages have left R2 at that k), not from a change of regime.

What it does not support:
- It does not show detection of any real fault. The disturbance is artificial and exact.
- The factor at which detection starts depends on how the regime is drawn. The first version (one regime from 0.0060 g to 0.0340 g) detected 99.7% at k = 1.5. The present R2 (0.0098 g to 0.0360 g) detects 9.0% at k = 1.5 and 100.0% at k = 2. Both detect a factor between 1.5 and 2, and both detect nothing in the all-regime model, but the exact factor is not a stable property of the data.
- The jump from a low rate to 100% is sharp. A possible reason is that the R2 test windows are tightly clustered, so a uniform scaling moves nearly all of them together. This is a hypothesis and was not tested.
- The false alarm rate varies by day, so R2 is not one steady baseline.
- R0, R1 and R3 have no baseline, so 12,749 of the 16,693 passed messages (76.4%) are not covered by any regime baseline.

## 10. Open problems

1. Cause of the axis rotation and how many windows outside quiet ones are affected (4.4).
2. Whether windows with large std and low gravity are corrupted (9.2).
3. What the very low vibration state is, and whether the pump ran (9.3).
4. Cause of the slow gravity drift (9.1).
5. Whether the 1,674 passed spiky windows are single-sample read errors or impulsive vibration (7.1).
6. Whether the first copy of a repeated run is valid (7.2).
7. Raw captures from the Pi, if any exist, were not accessible; they could test items 1, 2 and 5 directly.
8. Replace the two kurtosis summaries [5][6] with the primary papers, and check [7] against the official MPU-6050 datasheet.
9. The regime limits (9.4) are now derived from training days only. The tune and test counts still decide which regimes are modelled. The choice of three limits was made after the second boundary proved unstable, and is a declared design choice.
10. The limits at 0.0098 g and 0.0360 g depend on the kernel bandwidth and on the data used (9.4). The microphone does not support the boundary at 0.0098 g.
11. R0, R1 and R3 have no baseline because they lack held-out data (R1 narrowly). Their behaviour is not evaluated.
12. The regimes are descriptions of the sensor readings. Whether they correspond to pump states (off, idle, running) cannot be determined without a pump log or raw captures.
13. The factor at which the R2 baseline reacts (about 2) differs from the first version (about 1.5), so the factor is not a stable property of the data.

## 11. Wording for the thesis

Data cleaning used exploratory screening rules developed after inspection of the field export. Several limits lack independent justification and are reported as design choices with sensitivity analyses. The rules label records without altering sensor values. Passing them does not establish sensor accuracy, pump operation or pump health. An apparent rotation of accelerometer axis values was identified and its cause has not been confirmed; model features were built to be independent of axis order. The gravity check follows a slow drift in the accelerometer's average reading whose cause is unknown. The training data are screened and presumed normal; no pump state log or fault label was available. Because normal could not be defined from a pump state, four vibration regimes were derived, from training days only, from the density of the largest axis standard deviation, checked against the microphone centroid, and a separate baseline was fitted for the one regime with enough held-out data. The regimes describe sensor readings, not pump states, and the response of the baseline was tested only against an artificial amplitude increase.

## References

1. Analog Devices / Maxim, DS18B20 data sheet. https://wcm-cce.cldnet.analog.com/media/cn/technical-documentation/data-sheets/2812.pdf
2. Ada Derana, minimum temperatures, January 2026. https://www.adaderana.lk/news/117408/nuwara-eliya-records-lowest-temperature-at-74c-today
3. Ada Derana, minimum temperatures, January 2026. https://www.adaderana.lk/news/117238/nuwara-eliya-records-lowest-temperature-at-8c-today
4. NIST/SEMATECH e-Handbook, 1.3.5.17 Detection of Outliers. https://itl.nist.gov/div898/handbook/eda/section3/eda35h.htm
5. Search record describing kurtosis in bearing diagnosis. https://searchworks.jioinstitute.edu.in/articles/asx__181806262 (abstract-level record; replace with the primary paper)
6. Summary of Dyer and Stewart (1978), Detection of rolling element bearing damage by statistical vibration analysis, DOI 10.1115/1.3453905. https://www.bohrium.com/paper-details/detection-of-rolling-element-bearing-damage-by-statistical-vibration-analysis/811713730323677184-4058
7. InvenSense, MPU-6000/MPU-6050 Product Specification rev. 3.3, accelerometer table (consulted through a third-party copy). https://zh.datasheetq.com/pdf-html/140215/Unspecified/13page/MPU6000.html?lang=zh

Firmware and code evidence: `firmware/a1fw/` (`src/main.cpp`, `include/a1_features.h`) and `docs/A1_SYSTEM_SPEC.md`, repository main as read on 2026-11-28 and 2026-11-30.

## Appendix A: reproduce the v1 axis test and repeat counts

Run from `research/a1_mechanical/` after `02_flag.py`.

```python
import pandas as pd

df = pd.read_csv("data/processed/a1_flagged.csv.gz")
main = df[df.in_main_period & ~df.vib_missing].copy()
axes = "xyz"
means = [f"accel_{a}_mean" for a in axes]
main["S"] = main[means].sum(axis=1)
main["P"] = sum(main[f"accel_{a}_rms"] ** 2 for a in axes)
quiet = main[~main.vib_repeated & ~main.vib_spike
             & (main[[f"accel_{a}_std" for a in axes]].max(axis=1) < 0.05)]
top = quiet[means].abs().idxmax(axis=1)
print("quiet", len(quiet))
print(quiet.groupby(top)[means].median().round(3))
print(top.value_counts())
base = quiet[(top == "accel_z_mean") & ~quiet.vib_bad_gravity]
rotated = quiet[(top != "accel_z_mean") & ~quiet.vib_bad_gravity]
S0, P0 = base.S.median(), base.P.median()
match = ((rotated.S - S0).abs() < 0.02) & ((rotated.P - P0).abs() < 0.02)
print("rotated", len(rotated), "match", round(match.mean(), 3))
bad = main[main.vib_bad_gravity & ~main.vib_repeated]
print("bad gravity", len(bad), "S match", round(((bad.S - S0).abs() < 0.02).mean(), 3))
cols = sorted(c for c in df.columns if c.startswith("accel_"))
same = (df[cols] == df[cols].shift()).all(axis=1) & df.in_main_period
print("same as previous", same.sum())
```

## Appendix B: reproduce the v2 findings (sections 7.4, 9 and 8)

Run from `research/a1_mechanical/` after `04_flag_v2.py`. Temperature and current are used here only for description.

```python
import numpy as np
import pandas as pd

df = pd.read_csv("data/processed/a1_flagged_v2.csv.gz", index_col="time_utc",
                 keep_default_na=False, na_values=[""], dtype={"split": "string"})
df.index = pd.to_datetime(df.index, format="ISO8601", utc=True)
main = df[df.in_main_period].copy()
main["day"] = (main.index + pd.Timedelta(hours=5.5)).date
main["smax"] = main[[f"accel_{a}_std" for a in "xyz"]].max(axis=1)
main["ac_current"] = np.sqrt((main.current_rms_raw**2 - main.current_mean_raw**2).clip(lower=0))
ref = main[~main.vib_missing & ~main.vib_repeated].copy()      # present, not a repeat
quiet = ref[ref.smax < 0.05]

print("== A. gravity drift (quiet messages) ==")
per_day = quiet.groupby("day").vib_gravity_g.agg(["size", "median"])
print(per_day[per_day["size"] >= 100].round(4).T.to_string())
usable = quiet[~quiet.temp_reject].copy()
for c in ("vib_gravity_g", "temp_c"):
    usable[c + "_c"] = usable[c] - usable.groupby("day")[c].transform("median")
print("within-day correlation with temperature:",
      round(np.corrcoef(usable.vib_gravity_g_c, usable.temp_c_c)[0, 1], 3))
print("temperature spread within a day (median of daily 5th-95th percentile range, C):",
      round(usable.groupby("day").temp_c.agg(lambda t: t.quantile(.95) - t.quantile(.05)).median(), 1))
state = np.where(quiet.smax < 0.005, "very low", "other quiet")
print(quiet.assign(state=state).groupby(["split", "state"]).vib_gravity_g.median().round(4).to_string())
by_day = usable.groupby("day").agg(gravity=("vib_gravity_g", "median"), temp=("temp_c", "median"))
print("between-day correlation of daily medians:", round(by_day.gravity.corr(by_day.temp), 3),
      "over", len(by_day), "days")
train_q = quiet[quiet.split == "train"].vib_gravity_g
lo, hi = train_q.quantile([0.005, 0.995])
test_q = quiet[quiet.split == "test"].vib_gravity_g
print(f"fixed range from training {lo:.4f}-{hi:.4f}: quiet test messages outside =",
      int(((test_q < lo) | (test_q > hi)).sum()), "of", len(test_q))

print("\n== B. gravity against vibration size (non-repeated messages) ==")
ref["bin"] = pd.cut(ref.smax, [0, 0.005, 0.02, 0.05, 0.1, 0.3, 1, 100])
judged = ref[~ref.vib_gravity_no_reference]
t = judged.groupby("bin", observed=True).agg(messages=("smax", "size"),
        median_gravity=("vib_gravity_g", "median"), failed_check=("vib_bad_gravity", "mean"))
print(t.round(3).to_string())
big = ref[ref.smax > 0.3]
print("windows with largest std > 0.3 g:", len(big), "on", big.day.nunique(), "of",
      ref.day.nunique(), "days with non-repeated messages")
print("spiky share: above 0.3 g", round(big.vib_review_spike.mean(), 3),
      " other", round(ref[ref.smax <= 0.3].vib_review_spike.mean(), 3))

print("\n== C. very low vibration state (largest std < 0.005 g) ==")
ref["very_low"] = ref.smax < 0.005
print("share per day:"); print(ref.groupby("day").very_low.mean().round(2).to_string())
v = ref[ref.very_low]
print("std range", v.smax.min().round(5), "to", v.smax.max().round(5), "median", v.smax.median().round(5))
print(ref.groupby("very_low")[["mic_spectral_centroid_hz", "ac_current"]].median().round(1).to_string())

print("\n== D. counts ==")
nr = main[main.vib_gravity_no_reference]
print("no tracked reference:", len(nr), " of which not missing/repeat:",
      int((~nr.vib_missing & ~nr.vib_repeated).sum()))
passed = main[main.use_vibration]
print(passed.assign(state=np.where(passed.vib_review_low, "very low", "other"))
      .groupby(["split", "state"]).size().to_string())
```