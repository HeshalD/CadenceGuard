# Phase A: bearing frequencies and frequency coverage

The frequency table was supplied by the project owner (web calculator, SKF 6316 preset). The bearing designation (6316 C3 at both ends) and the rated speed (1485 min^-1) were read by the project owner from the motor nameplate (photo supplied); the accelerometer is on the motor.

## Environment
- Python 3.13.18, numpy 2.5.3, pandas 3.0.5

## Firmware constants used (read from the source)
- Accelerometer sampling 1000 Hz, Nyquist 500 Hz, window 1500 samples = 1.5 s, FFT 2048 points (zero-padded), Hann window
- Three band energies = equal thirds of 0 to Nyquist: low 0 to 166.7 Hz, mid 166.7 to 333.3 Hz, high 333.3 to 500 Hz
- Accelerometer low-pass setting: bandwidth 184 Hz (comment in mpu6050_fifo.h; the filter's real roll-off was not measured)
- Frequency resolution 1 / window = 0.67 Hz; bin spacing 0.488 Hz (zero-padding interpolates, it adds no resolution); Hann main lobe full width 2.67 Hz

## 0. Does the nameplate geometry reproduce the table?

Inputs: 8 balls of 28.575 mm (NSK datasheet, 6316C3), pitch diameter 125 mm (= (80 + 170) / 2, SKF page), contact angle 0 degrees (declared), shaft 24.75 Hz (1485 rpm, nameplate). d/D x cos(angle) = 0.2286.

| Line | Computed at 1485 rpm (Hz) | Table (Hz) | Computed minus table | Computed at 1500 rpm (Hz) | Shift, 1485 to 1500 rpm (Hz) |
|---|---:|---:|---:|---:|---:|
| BPFO | 76.37 | 76.4 | -0.03 | 77.14 | +0.77 |
| BPFI | 121.63 | 121.6 | +0.03 | 122.86 | +1.23 |
| BSF | 51.30 | 51.3 | +0.00 | 51.82 | +0.52 |
| FTF | 9.55 | 9.5 | +0.05 | 9.64 | +0.10 |

BSF 3rd minus BPFO 2nd: 1.18 Hz at 1485 rpm, 1.19 Hz at 1500 rpm. Both lines scale with speed, so the gap stays near 1.2 Hz.
1500 rpm is the synchronous speed of a 4-pole 50 Hz motor, the upper limit of motoring speed (arithmetic: 120 x 50 / 4). The nameplate 1485 rpm is the rated speed at full load; the speed at lighter load lies between the two. The owner reports NWSDB runs the motor at a fixed speed; this was not verified in the data.

## 1. Is the table internally consistent?

Harmonic columns against multiples of the fundamental (Hz):

| Frequency | Value | 2nd (table) | 2 x value | 3rd (table) | 3 x value | Spread of the three estimates of the fundamental |
|---|---:|---:|---:|---:|---:|---:|
| BPFO (outer race) | 76.4 | 152.7 | 152.8 | 229.1 | 229.2 | 0.05 |
| BPFI (inner race) | 121.6 | 243.3 | 243.2 | 364.9 | 364.8 | 0.05 |
| BSF (ball spin) | 51.3 | 102.6 | 102.6 | 153.9 | 153.9 | 0.00 |
| FTF (cage) | 9.5 | 19.1 | 19.0 | 28.6 | 28.5 | 0.05 |

Refined fundamentals (mean of value, 2nd / 2, 3rd / 3), Hz: BPFO 76.37, BPFI 121.63, BSF 51.30, FTF 9.53

Ball bearing relations used: BPFO + BPFI = n x fr and BPFO = n x FTF (n balls, fr shaft rotation frequency).

- BPFO / FTF = 8.02, closest integer ball count n = 8
- fr = (BPFO + BPFI) / n = 24.75 Hz = 1485 rpm
- From FTF = fr / 2 x (1 - x): x = d/D x cos(contact angle) = 0.230
- Predicted BSF = fr / (2x) x (1 - x^2) = 50.94 Hz (contact angle 0 assumed) against the table's 51.30 Hz: difference 0.36 Hz (0.7%)
- fr from BPFO alone with the same n and x: 24.80 Hz (difference 0.05 Hz)

This says the four fundamentals are consistent with a single ball bearing of this ball count at this speed. The ball count and speed inferred here from the table agree with the nameplate speed and the NSK ball count of section 0. This section is now only a cross-check.

## 2. Which firmware band holds each frequency?

| Frequency | Harmonic | Hz | Firmware band | Above the 184 Hz filter setting? |
|---|---:|---:|---|---|
| BPFO | 1 | 76.4 | low | no |
| BPFO | 2 | 152.7 | low | no |
| BPFO | 3 | 229.1 | mid | yes |
| BPFI | 1 | 121.6 | low | no |
| BPFI | 2 | 243.3 | mid | yes |
| BPFI | 3 | 364.9 | high | yes |
| BSF | 1 | 51.3 | low | no |
| BSF | 2 | 102.6 | low | no |
| BSF | 3 | 153.9 | low | no |
| FTF | 1 | 9.5 | low | no |
| FTF | 2 | 19.1 | low | no |
| FTF | 3 | 28.6 | low | no |

Count of the 12 listed frequencies by band: low 9, mid 2, high 1. Above the 184 Hz filter setting: 3 of 12.

The firmware keeps only the total energy of each third. Two lines in the same third cannot be told apart from the band energies, so the 22 model features cannot say which fault line (if any) is present.

## 3. Can a 1.5 s window separate the lines?

Pairs of lines from different fault types closer than the Hann main lobe (2.67 Hz):

| Line A | Line B | Distance (Hz) |
|---|---|---:|
| BPFO harmonic 2 (152.7 Hz) | BSF harmonic 3 (153.9 Hz) | 1.2 |

Shaft harmonics (k x 24.75 Hz, nameplate rated speed) within 2.67 Hz of a listed line (the line cannot be separated from that shaft harmonic in one window):

| Line | Harmonic | Hz | Nearest shaft harmonic k | Distance (Hz) |
|---|---:|---:|---:|---:|
| BSF | 1 | 51.3 | 2 | 1.80 |
| BPFO | 1 | 76.4 | 3 | 2.15 |
| BPFI | 1 | 121.6 | 5 | 2.15 |

Shaft harmonics here use the nameplate rated speed. The shaft speed varies a little with load (slip) and every line moves with it (section 0 gives the shift up to 1500 rpm). This part is a statement about what the window can resolve.

## 4. What the exported data say about the three bands

Share of total accelerometer band energy (sum of the three axes' sorted energies, i.e. the total_band_* columns) in each band. Median (10th to 90th percentile) over passed windows.

| Group | Windows | Low (0 to 167 Hz) | Mid (167 to 333 Hz) | High (333 to 500 Hz) |
|---|---:|---|---|---|
| all passed windows | 16693 | 74.2% (50.7% to 90.3%) | 23.6% (9.0% to 42.2%) | 0.6% (0.3% to 2.5%) |
| regime R0 | 5520 | 72.5% (70.5% to 74.5%) | 25.3% (23.4% to 27.3%) | 2.2% (2.0% to 2.5%) |
| regime R1 | 2296 | 85.9% (82.3% to 89.2%) | 13.5% (10.3% to 17.0%) | 0.5% (0.4% to 0.9%) |
| regime R2 | 3944 | 89.2% (86.9% to 94.7%) | 10.4% (5.1% to 12.6%) | 0.4% (0.2% to 0.5%) |
| regime R3 | 4933 | 61.3% (26.1% to 89.7%) | 34.9% (7.4% to 61.9%) | 0.6% (0.3% to 17.0%) |
| split train | 7839 | 72.5% (38.7% to 93.4%) | 25.3% (6.0% to 56.0%) | 0.6% (0.2% to 2.6%) |
| split tune | 2743 | 88.1% (80.2% to 90.0%) | 11.5% (9.5% to 18.2%) | 0.5% (0.4% to 1.6%) |
| split test | 6111 | 73.5% (70.7% to 89.4%) | 24.2% (10.3% to 27.0%) | 2.1% (0.3% to 2.4%) |

Regimes use the limits of step 2b (largest axis std, training days only).

