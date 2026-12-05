# A1 model size, operations and timing method and evidence (step 4b)

Version: step 4b, run 2026-12-05 on the step 2 Isolation Forest (`ISOLATION_FOREST_METHOD.md`) and the substitute gate of step 3 (`GATE_TEST_METHOD.md`)
Status: Exploratory. The timings were measured on a computer running Python. They are not ESP32 timings. Only the model size and the operation count carry over to the device, and neither was tested on the device.

## 1. How to read this report

This report follows the same rules as `CLEANING_METHOD.md`. Every item has one status:

| Status | Meaning |
|---|---|
| A: Supported | Follows from the algorithm, the code or arithmetic, and is reproducible. The stated limit of the claim still applies |
| B: Empirical | Observed in this run. It describes this computer and this data and has no independent validation |
| C: Not justified | A chosen number with no adequate evidence |
| D: Declared design choice | A choice made for a stated purpose, written down before the results that depend on it. It is not evidence that the choice is correct |

## 2. What step 4b asks

The proposal compares trigger latency against figures of under 10 ms to under 20 ms from the literature (proposal section 3.3). Step 4b asks what can be said about the cost of Tier 0 and Tier 1 with the data and the computer we have, without access to the device:
1. How large is the trained Isolation Forest?
2. How many operations does one window need?
3. How long does scoring take on this computer?

## 3. What can and cannot be shown

| Quantity | Depends on the computer? | Status |
|---|---|---|
| Number of nodes, bytes in a compact layout | No | A for the count, D for the layout |
| Comparisons per window | No | A |
| Scoring time in Python | Yes | B, and not a device time |
| Time of the feature pass on the ESP32 (FFTs, statistics) | Yes, on the ESP32 | Not available. The firmware prints `[FEAT] pass done in N ms` to the serial monitor. That line is not in the export |
| Time of Tier 1 on the ESP32 | Yes, on the ESP32 | Not available. The firmware read for this report (`firmware/a1fw/src` and `include`) holds no Isolation Forest code |

An estimate of the ESP32 time by multiplying operation counts by an assumed cost per operation was not made, because the cost per operation would be an assumption.

## 4. Method

### 4.1 Models (status A, same as step 2)

Five Isolation Forests with scikit-learn defaults (100 trees, 256 samples per tree), seeds 0 to 4, trained on the 7,839 training messages with the 22 features of `ISOLATION_FOREST_METHOD.md`. Step 2 averages the five scores. For timing, one forest and five forests are both reported, because a device would not have to run five.

### 4.2 Compact model and equivalence check (status D for the layout, A for the check)

The trained trees were exported to arrays: feature index, threshold, left child, right child and a leaf value `h` = depth of the leaf + c(training samples in that leaf), where c(n) is the average path length of the Isolation Forest paper [1]. The score is 2 to the power of minus (mean of `h` over the trees divided by c(256)). A scorer written only on these arrays was compared with scikit-learn's scores on all 16,693 passed messages, once with float64 thresholds and once with thresholds rounded to float32.

Size layout (declared): 8 bytes per tree node (feature index, float32 threshold or leaf value, right-child index; the left child is the next record). Internal nodes and leaves use the same 8 bytes. This is a size estimate for a layout we chose, not a measurement of any firmware.

### 4.3 Operations per window (status A)

A comparison is one test "feature <= threshold" at an internal node. The number of comparisons for a window is the number of edges from the root to the leaf it reaches, summed over the trees. It was counted for all 6,111 test windows.

### 4.4 Timing (status B)

Each step was timed one window at a time with `time.perf_counter_ns` on 500 test windows (after one untimed warm-up call), and the median, 95th and 99th percentile and the maximum are reported. Steps:
- Tier 0 gate: `sqrt(std_min² + std_mid² + std_max²) > threshold` in Python (the threshold is the 99th percentile of the training `total_std`, 0.8919 g, as in step 3).
- Score by scikit-learn: one call of `score_samples` per forest on one window.
- Score by the exported arrays, in pure Python: a loop over the trees and nodes with no library call.
- Batch: five forests scored on all 6,111 test windows at once with numpy, average per window.

The environment (operating system, processor, Python, numpy and scikit-learn versions) is written at the top of `results/summary.md`.

## 5. Results

The numbers in 5.1 to 5.3 do not depend on the computer. The timings in 5.4 are from the cloud computer used to test the script; the numbers on your computer will differ, and that is expected.

### 5.1 Size

| Seed | Nodes | Leaves | Deepest leaf | Size at 8 bytes per node |
|---:|---:|---:|---:|---:|
| 0 | 6,516 | 3,308 | 8 | 52.1 kB |
| 1 | 6,500 | 3,300 | 8 | 52.0 kB |
| 2 | 6,068 | 3,084 | 8 | 48.5 kB |
| 3 | 6,126 | 3,113 | 8 | 49.0 kB |
| 4 | 6,298 | 3,199 | 8 | 50.4 kB |

One forest is about 50 kB and five forests are about 252 kB. The board has 8 MB of PSRAM and 16 MB of flash (`docs/A1_SYSTEM_SPEC.md`), so by arithmetic one forest is about 0.6% of the PSRAM. How much memory is free at run time was not checked.

### 5.2 The compact model reproduces scikit-learn

| Check | Result |
|---|---:|
| Largest score difference, float64 arrays | 7.2e-14 |
| Largest score difference, float32 thresholds | 7.2e-14 |
| Windows whose alarm decision changes with float32 thresholds | 0 of 16,693 |

The arrays hold the model. This does not show that the model runs on the ESP32.

### 5.3 Comparisons per test window

| Model | Median | 99th percentile | Maximum |
|---|---:|---:|---:|
| One forest (100 trees) | 800 | 800 | 800 |
| Five forests (500 trees) | 3,997 | 4,000 | 4,000 |

Every tree stops at its depth limit of 8 for nearly every window, so one forest needs 800 comparisons, 100 leaf lookups, a sum and one power. The depth limit follows from the default of 256 samples per tree (ceil of log2 of 256 is 8).

### 5.4 Timing on the test computer (Linux, x86-64 cloud machine, Python 3.13, scikit-learn 1.9.1)

| Step | Median | 99th percentile | Maximum |
|---|---:|---:|---:|
| Tier 0 gate (Python) | 109 ns | 197 ns | 1.4 µs |
| Score, one forest, scikit-learn call | 3.50 ms | 5.52 ms | 5.58 ms |
| Score, five forests, scikit-learn calls | 18.01 ms | 25.43 ms | 65.78 ms |
| Score, one forest, pure Python walk | 49.7 µs | 80.5 µs | 122.7 µs |
| Score, five forests, pure Python walk | 266.0 µs | 490.1 µs | 828.1 µs |
| Five forests, numpy batch of 6,111 windows | 32.6 µs per window (average) | | |

## 6. What the results support

1. The model is small. One forest is about 50 kB in a compact layout, and a scorer on the exported arrays reproduces scikit-learn's scores to 1e-13 and changes no alarm decision with float32 thresholds (status A).
2. Scoring one window needs 800 comparisons for one forest, 4,000 for five. This count is the same on any computer (status A).
3. The Tier 0 gate costs three squares, one sum and one comparison, which was about 0.1 µs in Python on the test computer (status B).
4. The scikit-learn call takes 3.5 ms per forest per window, and the same model scored through plain arrays in Python takes about 50 µs. The difference shows that most of the scikit-learn time is call overhead, not model evaluation (status B).

## 7. What the results do not support

- They do not give a latency for the ESP32. A time in Python on a computer cannot be quoted as the device's trigger latency, and it cannot be compared with the 8 ms to 20 ms figures of the proposal as if it were.
- They do not give the time of the feature pass (the statistics and the FFTs), which is the larger part of any sensor-to-trigger time. The firmware measures it itself; the value is not in the export.
- They do not show that the model runs on the ESP32. No Isolation Forest code exists in the firmware read for this report.
- The scikit-learn times (18 ms for five forests) are close to the benchmark by coincidence of overhead. They must not be presented as a result against it.
- Timing on one computer, with one process and a warm cache, says little about the worst case on a loaded device. The maximum values are single slow calls and are not bounds.

## 8. Open problems

1. The ESP32's time for the feature pass and for scoring. A short serial capture of the `[FEAT] pass done in N ms` line gives the first. The second needs the forest running on the device, timed with `micros()` around the scoring call.
2. The layout of 8 bytes per node is declared, not tested on the device.
3. Whether one forest is enough in place of five (a robustness choice in step 2) was not evaluated here. Fewer trees would reduce size and comparisons in proportion.
4. The firmware contains no Tier 1. This is a design and implementation gap, not a result.
5. Sensor-to-trigger latency as defined in the proposal includes sampling a window (1.5 s of accelerometer data per feature pass, `feature_config.h`). That sampling time is far larger than any scoring time here and is a property of the design, not of the model.

## 9. Wording for the thesis

The trained Isolation Forest (100 trees, 256 samples per tree) has about 6,000 nodes, about 50 kB in a compact array layout, and an array-based scorer reproduces the library's scores to 1e-13 with no change in alarm decisions at float32 precision. Scoring one window needs 800 threshold comparisons for one forest and 4,000 for the five forests used in the experiments. On a computer running Python, the cheap Tier 0 gate took about 0.1 µs and scoring one forest through plain arrays about 50 µs. These are not device timings. The latency of the ESP32 for feature extraction and scoring was not measured in this study, and no comparison with latency figures from the literature is made.

## References

1. Liu FT, Ting KM, Zhou Z-H. Isolation Forest. 2008 Eighth IEEE International Conference on Data Mining, 2008. https://doi.org/10.1109/ICDM.2008.17 (record checked at Crossref; the paper was not read for this report; the average path length c(n) was taken from scikit-learn's implementation, whose output the exported model reproduces)

Firmware and specification evidence: `firmware/a1fw/include/feature_config.h`, `firmware/a1fw/src`, `firmware/a1fw/include`, and `docs/A1_SYSTEM_SPEC.md` (board: ESP32-S3-WROOM-1-N16R8, 16 MB flash, 8 MB PSRAM).

## 10. Reproduce

From `research/a1_mechanical/05_timing` with the project environment (`scikit-learn>=1.4`):

```
..\..\..\.venv\Scripts\python 01_timing_and_model_size.py
```

Expected on any computer: five forests with about 6,000 to 6,500 nodes each (seed 0: 6,516), deepest leaf 8, one forest about 52 kB; equivalence differences below 1e-12; 0 alarm decisions changed; 800 comparisons for one forest. The timings will differ. The output is `results/summary.md`; it needs `a1_model_table_v2.csv.gz`.
