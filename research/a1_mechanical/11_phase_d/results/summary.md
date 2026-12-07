# Phase D (offline slice): explanation layer and current channel

Regimes and alarms describe sensor readings. They are NOT pump states or faults (no pump log, no event log exists).

## Environment
- Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1, scikit-learn 1.9.1
- Forest threshold (99th percentile of tune scores): 0.7332; features: 22; messages: 16,693

## D1. Random Forest surrogate of the step 2 forest alarms

Setting (D, my pick): 300 trees, class_weight balanced_subsample, other scikit-learn defaults, seeds 0 to 4. Trained on the train days only (labels: forest alarm yes or no, 91 of 7,839); tune and test days are held out.

| Held-out set | Forest alarms | Recall of the surrogate (median, range over seeds) | Precision (median, range) |
|---|---:|---|---|
| train (in-sample) | 91 | 100% (100% to 100%) | 100% (100% to 100%) |
| tune | 28 | 100% (100% to 100%) | 90% (90% to 93%) |
| test | 15 | 80% (80% to 80%) | 92% (92% to 92%) |
| tune + test | 43 | 93% (93% to 93%) | 91% (91% to 93%) |

Fidelity here means agreement with the forest's alarms, not with any pump condition.

Top 5 features by impurity importance (median over seeds), next to how often LIME named each as one of its three reasons (step 4c, all 134 alarms):

| Feature | RF importance | Alarms where LIME named it |
|---|---:|---:|
| band_mid_energy_mid | 0.162 | 0 |
| total_band_mid | 0.139 | 0 |
| band_mid_energy_min | 0.112 | 0 |
| band_low_energy_mid | 0.096 | 0 |
| total_band_high | 0.095 | 27 |

Top 3 of the surrogate: band_mid_energy_mid, total_band_mid, band_mid_energy_min. Top 3 of LIME: band_high_energy_max, band_high_energy_min, band_high_energy_mid. Shared: 0 of 3.
Impurity importance is computed on the training days and is biased towards features with many distinct values (a known property of the method; not tested here). It describes the surrogate, not the forest and not the pump.
The two lists differ because they answer different questions: the surrogate's importance is global (what separates alarms from non-alarms across the training days), LIME's reasons are local (what pushes one window's score). Both describe the same forest, so a gateway message built from one would read differently from one built from the other (B). Which one a reader should trust is not settled by this data; step 4c's occlusion check already found only partial agreement with LIME.

## D2. What the export holds for the current channel

The export has two numbers per message for the current channel: `current_mean_raw` and `current_rms_raw`, in raw counts (units not stated in the export). No spectrum is stored, and the raw captures are not in the export, so no motor current spectrum and no Park/DQ vector can be computed from it.

Assumption (D): `current_rms_raw` is the root mean square of the same raw samples as `current_mean_raw`, offset included. Consistent with it: rms is below the mean in 0 of 42,897 messages (it cannot be for the same samples). It does not prove it; the firmware computation is the source to check. Under it the alternating part is AC = sqrt(rms^2 - mean^2).

- Mean of the raw counts: median 1287.7, 1st to 99th percentile 1204.3 to 1411.7
- AC part (counts): median 105.1, 1st to 99th percentile 78.7 to 134.2, minimum 49.5, maximum 184.9; no message is near zero, none is bimodal (share of messages with AC below 40 counts: 0.00%)
- Lag-1 autocorrelation of AC over messages that passed the vibration checks: 0.51

| Split | Messages | AC median | AC 1st to 99th percentile |
|---|---:|---:|---|
| train | 7,839 | 107.0 | 90.6 to 130.8 |
| tune | 2,743 | 104.3 | 86.4 to 134.5 |
| test | 6,111 | 110.9 | 95.9 to 134.3 |

Spearman correlation of AC with each of the 22 vibration features, messages that passed the vibration checks (16,693): largest absolute value 0.049 (band_high_energy_mid); with the mean counts the largest is 0.177.

What this shows: the alternating part of the current channel is steady (about 105 counts, 79 to 134 over 98% of messages) and does not follow the vibration level. What it does not show: what the 105 counts are. They could be motor current, mains pickup on an unloaded lead or a noise floor; the export cannot tell. It is therefore not shown to be a motor on/off signal (C), and no pump state is taken from it.

## D3. Where a bearing defect would appear in the line current (arithmetic)

Inputs: mains 50 Hz (assumed; the plate is a 50 Hz motor), shaft 24.75 Hz at 1485 rpm (rated, not measured), bearing frequencies from Phase A (8 balls of 28.575 mm, pitch 125 mm, contact angle 0 declared). Current channel: 1000 Hz for 1.5 s (step 4a constants, firmware config, not measured), so the Nyquist limit is 500 Hz and the bin spacing is 0.67 Hz (zero padding does not improve it). Whether the node low-pass filters before sampling is not known.

Line-current components expected at |f_mains +/- k x f_v| for a vibration frequency f_v (form as stated in the sources at the end; only search extracts of them were read, not the full texts). Distance to the nearest mains harmonic (multiples of 50 Hz) is given because a line closer than the bin spacing cannot be told from it.

| f_v | f_v (Hz) | k | Line (Hz) | Nearest mains harmonic (Hz) | Distance (Hz) | Resolvable (distance above 2 bins) | Shift at 1500 rpm (Hz) |
|---|---:|---:|---:|---:|---:|---|---:|
| BPFO | 76.37 | 1 | 26.37 | 50 | 23.63 | yes | +0.77 |
| BPFO | 76.37 | 1 | 126.37 | 150 | 23.63 | yes | +0.77 |
| BPFO | 76.37 | 2 | 102.74 | 100 | 2.74 | yes | +1.54 |
| BPFO | 76.37 | 2 | 202.74 | 200 | 2.74 | yes | +1.54 |
| BPFI | 121.63 | 1 | 71.63 | 50 | 21.63 | yes | +1.23 |
| BPFI | 121.63 | 1 | 171.63 | 150 | 21.63 | yes | +1.23 |
| BPFI | 121.63 | 2 | 193.26 | 200 | 6.74 | yes | +2.46 |
| BPFI | 121.63 | 2 | 293.26 | 300 | 6.74 | yes | +2.46 |
| BSF | 51.30 | 1 | 1.30 | 0 | 1.30 | NO | +0.52 |
| BSF | 51.30 | 1 | 101.30 | 100 | 1.30 | NO | +0.52 |
| BSF | 51.30 | 2 | 52.61 | 50 | 2.61 | yes | +1.04 |
| BSF | 51.30 | 2 | 152.61 | 150 | 2.61 | yes | +1.04 |
| FTF | 9.55 | 1 | 40.45 | 50 | 9.55 | yes | -0.10 |
| FTF | 9.55 | 1 | 59.55 | 50 | 9.55 | yes | +0.10 |
| FTF | 9.55 | 2 | 30.91 | 50 | 19.09 | yes | -0.19 |
| FTF | 9.55 | 2 | 69.09 | 50 | 19.09 | yes | +0.19 |

Lines closer to a mains harmonic than two bins: 2 of 16. Lines above Nyquist: 0. Shaft-frequency sidebands for comparison: 25.25 Hz and 74.75 Hz.

Two limits no arithmetic removes: (1) published work reports bearing signatures are harder to detect in the current than in vibration, inner race defects especially, so a non-detection in the current is weak evidence; (2) the sensor in use is on the motor, and the current sees the motor bearings only if the defect modulates the air gap.

## Park/DQ channel: what it needs

A Park (dq) vector is built from the phase currents: the alpha and beta components need at least two independent phase currents (for example i_alpha = i_a and i_beta = (i_a + 2 i_b) / sqrt(3)), and the dq rotation then needs the supply angle. The node has one clamp on one conductor (as the project documents describe it; confirm), so the vector cannot be formed from this sensor as it is (A, by the definition; textbook check pending as for the Phase A formulas). A single-phase quadrature built another way (for example from a Hilbert transform) is a different method; whether it is used in the literature for this purpose was not checked here (C until sourced).

Needed to go further (for you): a second clamp on another phase, or confirm the current is single-phase; the clamp model and burden (the full-scale count range decides whether 105 counts is a motor current or hum); and one raw 1.5 s current capture from the Pi, to see the line spectrum.

## Sources (extracts read on 2026-12-08; full texts not read, so formulas are not yet checked against them)

- Blödt M. et al., models for bearing damage detection in induction motors using stator current analysis (IEEE Trans. Ind. Electron.), HAL copy: https://hal.archives-ouvertes.fr/hal-00270747/file/04438690.pdf
- Immovilli F., Cocconcelli M., experimental investigation of shaft radial load effect on bearing fault signatures detection (IEEE Trans. Ind. Appl.), post-print: https://iris.unimore.it/bitstream/11380/1152657/3/POST_PRINT_tia.2016.2633236.pdf
- Stator current analysis for bearing damage detection in induction motors (abstract: current signatures are harder to detect than vibration, inner race very difficult): https://khazna.ku.ac.ae/en/publications/stator-current-analysis-for-bearing-damage-detection-in-induction/
- The form |f_fundamental +/- k f_v| is printed in the text of US patent 9645046 (https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9645046), a weak source; check it in Blödt or Schoen before thesis use.

