# Step 4b: model size, operations per window and timing on this computer

Timings are for this computer running Python. They are NOT ESP32 timings.

## Environment
- Platform: Windows-11-10.0.26200-SP0
- Processor: Intel64 Family 6 Model 186 Stepping 2, GenuineIntel
- Python 3.13.3, numpy 2.5.5, scikit-learn 1.9.1
- Training windows: 7,839; features: 22; seeds: [0, 1, 2, 3, 4]

## Size of the forests (compact layout: 8 bytes per tree node)

| Seed | Trees | Nodes | Leaves | Deepest leaf | Size |
|---:|---:|---:|---:|---:|---:|
| 0 | 100 | 6,516 | 3,308 | 8 | 52.1 kB |
| 1 | 100 | 6,500 | 3,300 | 8 | 52.0 kB |
| 2 | 100 | 6,068 | 3,084 | 8 | 48.5 kB |
| 3 | 100 | 6,126 | 3,113 | 8 | 49.0 kB |
| 4 | 100 | 6,298 | 3,199 | 8 | 50.4 kB |

- One forest: about 52.1 kB. Five forests: about 252.1 kB.
- max_samples used by scikit-learn per tree: 256

## Does the compact model reproduce scikit-learn?
- Largest score difference, float64 arrays: 7.23e-14
- Largest score difference, float32 thresholds: 7.23e-14
- Windows (of 16,693) whose alarm decision changes with float32 thresholds: 0
- Pure Python walk against the vectorised export (20 windows): 0.00e+00

## Comparisons needed to score one test window
A comparison is one 'is feature <= threshold' test at a tree node.

| Model | Median | 99th percentile | Maximum |
|---|---:|---:|---:|
| One forest (100 trees) | 800 | 800 | 800 |
| Five forests (500 trees) | 3997 | 4000 | 4000 |

## Timing on this computer (500 test windows, one at a time)

| Step | Median | 95th percentile | 99th percentile | Maximum |
|---|---:|---:|---:|---:|
| Tier 0 gate on total_std (Python) | 300 ns | 400 ns | 500 ns | 3.6 us |
| Score, one forest, scikit-learn call | 6.59 ms | 12.53 ms | 14.87 ms | 22.03 ms |
| Score, five forests, scikit-learn calls | 36.24 ms | 67.76 ms | 88.13 ms | 117.28 ms |
| Score, one forest, pure Python walk of the exported arrays | 105.8 us | 153.6 us | 175.6 us | 253.1 us |
| Score, five forests, pure Python walk of the exported arrays | 491.1 us | 680.5 us | 956.8 us | 1.18 ms |

- Five forests scored as one batch of 6,111 windows with numpy: 94.2 us per window (average).

## Settings
```json
{
  "seeds": [
    0,
    1,
    2,
    3,
    4
  ],
  "timed_windows": 500,
  "node_bytes": 8,
  "gate_percentile": 99.0,
  "gate_threshold_g": 0.8919311000100528,
  "isolation_forest": "scikit-learn defaults",
  "features": [
    "std_min",
    "std_mid",
    "std_max",
    "skewness_min",
    "skewness_mid",
    "skewness_max",
    "kurtosis_min",
    "kurtosis_mid",
    "kurtosis_max",
    "band_low_energy_min",
    "band_low_energy_mid",
    "band_low_energy_max",
    "band_mid_energy_min",
    "band_mid_energy_mid",
    "band_mid_energy_max",
    "band_high_energy_min",
    "band_high_energy_mid",
    "band_high_energy_max",
    "total_std",
    "total_band_low",
    "total_band_mid",
    "total_band_high"
  ]
}
```
