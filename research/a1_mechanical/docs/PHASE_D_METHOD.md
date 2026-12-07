# Phase D (offline slice): explanation layer and current channel

Status labels: **A** supported, **B** empirical, **C** not justified, **D** declared design choice.
Regimes and alarms describe sensor readings. They are NOT pump states or faults.

## 1. What Phase D asks and what can be done here

| Task in the plan | Possible here? | What is done |
|---|---|---|
| Pi-gateway explanation layer (LIME / Random Forest) | Offline on the export; not on the Pi | Step 4c (LIME) plus D1 (Random Forest surrogate) |
| Park/DQ current channel | No: one clamp, no spectrum in the export | D2 (what the export holds), D3 (frequency arithmetic), requirements |
| Log real fault events as informal labels | Template only | `fault_event_log_template.csv` |

## 2. D1: Random Forest surrogate (D settings)
300 trees, class_weight balanced_subsample, other scikit-learn defaults, seeds 0 to 4. Trained on train days to copy the step 2 forest alarm (yes or no); evaluated on tune and test days.
- Result (B): on held-out days it reproduces 93% of the forest alarms (tune 100%, test 80%) with 91% precision. This is agreement with the forest, not with a pump condition.
- Its top features are mid-band energies (band_mid_energy_mid, total_band_mid, band_mid_energy_min). LIME's top reasons (step 4c) are high-band energies. Shared in the top 3: 0 of 3. The two are different questions (global against local), so the gap is not an error, but an explanation text would read differently depending on the method (B). Which to deploy is not settled here.
- Impurity importance is a known biased measure; permutation importance was not run.

## 3. D2: the current channel in the export (B)
Only `current_mean_raw` and `current_rms_raw` (counts) exist. Under the declared assumption that rms includes the offset, the alternating part is AC = sqrt(rms^2 - mean^2): median 105.1 counts, 1st to 99th percentile 78.7 to 134.2, never near zero, not bimodal, correlation with the 22 vibration features at most 0.049 (absolute). It is not shown to be a motor on/off signal (C). What the 105 counts are (motor current, hum, noise floor) cannot be told from this export. The assumption can be checked in the firmware source.

## 4. D3: frequencies (A arithmetic, formula form from literature extracts, check pending)
At 1485 rpm and 50 Hz mains, lines |50 +/- k f_v| for k = 1, 2 and the four bearing frequencies all lie below the 500 Hz Nyquist limit. With a 1.5 s window the bin spacing is 0.67 Hz; 2 of the 16 lines (both BSF, k = 1) lie within two bins of a mains harmonic and cannot be separated from it. At 1500 rpm the lines shift by up to 2.5 Hz, so speed must be known to within a fraction of a Hz to place a line. Literature extracts say bearing signatures are harder to see in the current than in vibration.

## 5. Park/DQ
Needs at least two phase currents (A, by the definition; textbook check pending). The node has one clamp (confirm), so a Park vector cannot be formed. A single-phase alternative was not sourced (C).

## 6. Thesis wording
"The current channel was not used to infer pump state. A Park/DQ analysis requires at least two phase currents; the deployed node measures one. Bearing-related line-current frequencies were computed for the nameplate speed, and two of sixteen coincide within the 0.67 Hz spectral resolution with mains harmonics."

## 7. Fault event log
`fault_event_log_template.csv`: one row per observation, with who saw it, where, how found, evidence, work order and who confirmed the cause. Labels stay out of training; they are used only to evaluate (Phase C matching rule).

## 8. Open problems
1. No spectrum of the current: need one raw 1.5 s current capture from the Pi.
2. Clamp model, burden and number of clamps unknown; units of the counts unknown.
3. Firmware computation of `current_rms_raw` not checked (the AC assumption).
4. The line-frequency formula is not checked against a full text (Blödt 2008 or Schoen).
5. Explanation layer not run on the Pi; no timing there.
6. RF and LIME disagree on the top features; no pump truth to decide between them.
7. No fault event exists; fidelity is to the forest only.
