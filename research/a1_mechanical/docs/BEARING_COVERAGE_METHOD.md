# Phase A: bearing fault frequencies and what the A1 accelerometer path can see

Status labels: **A** Supported (arithmetic or firmware constants, checked by the script). **B** Empirical (a measured number on this data only). **C** Not justified (no evidence in this folder). **D** Declared design choice or declared input.

## 1. How to read this report
Numbers come from `results/summary.md`, written by `01_bearing_and_coverage.py`. The figure is `results/fig_a1_frequency_coverage.png`. The frequency table is an **input** supplied by the project owner: the output of a web bearing-frequency calculator with the SKF 6316 preset. The bearing designation and the rated speed were read by the project owner from the motor nameplate (photo supplied, WAT 280M4C-40-KI-H, 2016): drive end 6316 C3, non-drive end 6316 C3, 50 Hz, 1485 min^-1, 90 kW. The accelerometer is on the motor (owner). The owner reports that NWSDB runs the motor at a fixed speed; this was not checked in the data (D).

## 2. Question
Phase A of the plan asks to "calculate BPFO/BPFI/BSF/FTF against actual bearing geometry" and "verify sensor frequency coverage before potting and deployment". With no bench and no raw spectra in the export, we can ask four things on paper and in the exported data:
0. Does the geometry of the nameplate bearing reproduce the supplied frequencies, and how far do the lines move with motor speed?
1. Do the supplied frequencies fit one bearing?
2. Which of the firmware's three bands holds each one?
3. Can a 1.5 s window separate them?
4. Where is the energy in the exported data?

## 3. Inputs and method
| Item | Value | Status |
|---|---|---|
| Fault frequencies (Hz), fundamental / 2nd / 3rd | BPFO 76.4 / 152.7 / 229.1; BPFI 121.6 / 243.3 / 364.9; BSF 51.3 / 102.6 / 153.9; FTF 9.5 / 19.1 / 28.6 | D (supplied, web calculator) |
| Bearing designation | 6316 C3 at drive end and non-drive end | A (nameplate photo, read by the owner) |
| Rated shaft speed | 1485 min^-1 = 24.75 Hz at 50 Hz (rated, full load) | A for the rating; the running speed is not measured (C) |
| Bore, outside diameter, width | 80 / 170 / 39 mm; pitch diameter 125 mm = (80 + 170) / 2 | A (SKF 6316 page, supplied PDF; arithmetic) |
| Ball count and ball diameter | 8 balls, 28.575 mm | A (NSK datasheet for 6316C3; the SKF page does not list them) |
| Contact angle | 0 degrees | D (declared choice for a deep groove ball bearing) |
| Accelerometer position | on the motor | owner statement (D) |
| Accelerometer sampling, window, FFT | 1,000 Hz, 1,500 samples (1.5 s), 2,048-point FFT with Hann window | A (read from `config.h`, `feature_config.h`, `a1_features.h`) |
| Firmware bands | equal thirds of 0 to 500 Hz: low 0 to 166.7, mid 166.7 to 333.3, high 333.3 to 500 Hz | A (read from `a1_features.h`) |
| Accelerometer low-pass setting | bandwidth 184 Hz | A for the setting (a comment in `mpu6050_fifo.h`); the real roll-off was not measured (C) |
| Resolution | 1 / window = 0.67 Hz; Hann main lobe full width 2.67 Hz; zero-padding to 2,048 points adds interpolation, not resolution | A |

## 4. Results
| Check | Result | Status |
|---|---|---|
| Fundamentals computed from geometry at 1485 rpm against the table | BPFO 76.37, BPFI 121.63, BSF 51.30, FTF 9.55 Hz; largest difference 0.05 Hz (rounding of the table) | A |
| Shift of each line from 1485 rpm to 1500 rpm (synchronous speed, upper limit) | BPFO +0.77, BPFI +1.23, BSF +0.52, FTF +0.10 Hz | A (arithmetic) |
| BSF 3rd against BPFO 2nd at 1485 and 1500 rpm | 1.18 and 1.19 Hz apart; both scale with speed, so the gap does not close or open | A |
| Harmonic columns agree with multiples of the fundamental | spread of the three estimates of each fundamental 0.00 to 0.05 Hz | A |
| Ball count from BPFO / FTF (cross-check) | 8.02, so n = 8, same as the NSK datasheet | A |
| Shaft speed from (BPFO + BPFI) / n (cross-check) | 24.75 Hz = 1,485 rpm, same as the nameplate | A |
| d/D x cos(contact angle) from the rounded FTF | 0.230; the geometry gives 0.2286, which explains the earlier 0.7% BSF gap (rounding of FTF) | A |
| Lines per firmware band (12 lines) | low 9, mid 2, high 1 | A |
| Lines above the 184 Hz filter setting | 3 of 12 (229.1, 243.3 and 364.9 Hz) | A |
| Lines from different faults closer than 2.67 Hz | 1 pair: BPFO 2nd (152.7 Hz) and BSF 3rd (153.9 Hz), 1.2 Hz apart | A |
| Fundamentals within 2.67 Hz of a shaft harmonic (nameplate rated speed) | BSF (51.3 Hz, 2X, 1.80 Hz), BPFO (76.4 Hz, 3X, 2.15 Hz), BPFI (121.6 Hz, 5X, 2.15 Hz) | A at the rated speed; the ratios do not change with speed, so the distances scale by at most 1% |
| Share of accelerometer band energy, all passed windows (median, 10th to 90th percentile) | low 74.2% (50.7 to 90.3), mid 23.6% (9.0 to 42.2), high 0.6% (0.3 to 2.5) | B |
| Same by regime, median low / mid / high | R0 72.5 / 25.3 / 2.2; R1 85.9 / 13.5 / 0.5; R2 89.2 / 10.4 / 0.4; R3 61.3 / 34.9 / 0.6 | B |

![Frequency coverage](results/fig_a1_frequency_coverage.png)

**Figure A1.** (a) The twelve listed lines against the firmware's three bands, the 184 Hz filter setting, and multiples of the nameplate shaft speed. (b) Median share of the accelerometer's band energy in each band, by regime of step 2b (16,693 passed windows). Medians of the three shares need not add to 100.

## 5. What the results support
1. The geometry of the 6316 C3 bearing (8 balls of 28.575 mm, pitch diameter 125 mm, contact angle 0 declared) at the nameplate 1485 rpm reproduces the supplied table to within the table's rounding. The same bearing is listed at both ends of the motor, so the table applies at either end. (A)
2. Nine of the twelve lines are in the firmware's low band, two in mid, one in high. (A)
3. The firmware keeps only the total energy of each third, so the 22 model features cannot say which fault line is present, only that energy in a broad band changed. (A)
4. A 1.5 s window cannot separate BPFO 2nd from BSF 3rd, and the fundamentals of BSF, BPFO and BPFI each sit within about 2 Hz of a shaft harmonic at the rated speed. A narrow-band check on one window cannot tell them apart from a shaft harmonic. (A)
5. In the exported data most accelerometer band energy is in the low band (median 74%) and very little in the high band (median 0.6%). (B)

## 6. What the results do not support
1. That the bearing fitted is the one on the plate. The plate lists the designation; the bearing itself was not inspected, and bearings may have been replaced since 2016. (C)
1a. That the running speed is 1485 rpm. This is the rated full-load speed; the speed at lighter load is higher, up to 1500 rpm. The lines move by up to 0.8 (BPFO), 1.2 (BPFI) and 0.5 Hz (BSF), less than the 2.67 Hz main lobe. The owner reports that NWSDB runs the motor at a fixed speed; no speed log or tachometer was seen. (C)
1b. That the pump's own bearings are covered. The nameplate and the accelerometer are on the motor; the pump bearings are a different part and are not in this table. (C)
2. That any fault line is present in the data. The export has band totals, not spectra. (C)
3. That the A1 sensor can see all twelve lines. Three are above the 184 Hz setting and the filter's real roll-off is unmeasured. (C)
4. That 1,000 Hz sampling is enough to detect bearing faults. Whether bearing faults show up below 500 Hz on this machine was not checked in this repo and needs a literature check and a bench test. (C)
5. That the high-band features LIME named in step 4c relate to a bearing line. Only one listed line is in the high band, and the high band holds a median 0.6% of the energy. (C)

## 7. Open problems
- The real running speed (tachometer, or a clear shaft-order peak in a raw capture) in place of the rated speed. The ball count and diameter from the manufacturer's data for the exact bearing make fitted (the plate gives the designation, not the make).
- The real response of the accelerometer path above 150 Hz: a bench test with a shaker or a known tone at about 50, 100, 150, 200, 300 and 400 Hz, read from a raw capture. Not done.
- The two-tier gate and the sensor wiring were not bench-tested. Not done.
- Design options for seeing the lines, not tested: (a) compute narrow-band energies on the Pi from the raw captures the node already sends every 5 minutes; (b) add a few narrow-band energies around the listed lines to the node's telemetry. Each needs the real running speed first.

## 8. Thesis wording (use as written)
"The motor nameplate lists a 6316 C3 deep groove ball bearing at both the drive end and the non-drive end and a rated speed of 1,485 rpm (24.75 Hz) at 50 Hz. With 8 balls of 28.575 mm (manufacturer datasheet), a pitch diameter of 125 mm and a contact angle of 0 degrees (declared), the standard ball bearing relations give BPFO 76.4, BPFI 121.6, BSF 51.3 and FTF 9.5 Hz, matching the supplied table. The running speed is not measured: between the rated speed and the 1,500 rpm synchronous speed the lines move by at most 1.2 Hz. Nine of the twelve listed frequencies fall in the firmware's lowest third of the spectrum (0 to 167 Hz) and three lie above the accelerometer's 184 Hz bandwidth setting. Because the firmware retains only the total energy of each third, the model features cannot identify a specific fault frequency, and a 1.5 s window cannot separate one pair of listed lines or separate three fundamentals from shaft harmonics at the rated speed. The exported data contain no spectra, so no fault frequency was sought or found."

## 9. Reference
Firmware evidence: `firmware/a1fw/include/config.h`, `feature_config.h`, `mpu6050_fifo.h`, `a1_features.h`, repository main as read on 2026-12-06. The bearing relations used are the standard ball bearing formulas (BPFO + BPFI = n x fr; BPFO = n x FTF; FTF and BSF from the diameter ratio). They were applied as written here and not re-checked against a published textbook in this session. The computed values match the supplied web-calculator table, which is an agreement between two implementations of the same formulas, not an independent validation.
Sources for the inputs: motor nameplate photo (WAT 280M4C-40-KI-H, 2016; owner's photo); SKF 6316 product page (PDF supplied, printed 2026-08-20); NSK datasheet for 6316C3, https://www.oss.nsk.com/6316c3-apn.html (8 balls, 28.575 mm), read on 2026-12-06.

## 10. Reproduce
```
cd research/a1_mechanical/08_phase_a
python 01_bearing_and_coverage.py
```
Needs `data/processed/a1_model_table_v2.csv.gz` (step 1) and `02_isolation_forest/results/regimes_summary.md` (step 2b), plus `matplotlib`. Writes `results/summary.md` and `results/fig_a1_frequency_coverage.png`.
