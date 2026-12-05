# Step 4d: Isolation Forest compared with one-feature thresholds

## Environment
- Python 3.13.18, numpy 2.5.3, scikit-learn 1.9.1
- Isolation Forest threshold 0.7332; forest alarms: train 91, tune 28, test 15
- One-feature rule: value above the 99th percentile of that feature on the tune split

## Top 5 features by overlap on train + tune (chosen without test)

| Feature | Split | Forest alarms | Rule alarms | Both | Forest only | Rule only | Spearman rho |
|---|---|---:|---:|---:|---:|---:|---:|
| total_band_mid | train | 91 | 80 | 73 | 18 | 7 | 0.74 |
| total_band_mid | tune | 28 | 28 | 26 | 2 | 2 | 0.58 |
| total_band_mid | test | 15 | 11 | 10 | 5 | 1 | 0.61 |
| band_mid_energy_min | train | 91 | 90 | 70 | 21 | 20 | 0.67 |
| band_mid_energy_min | tune | 28 | 28 | 26 | 2 | 2 | 0.32 |
| band_mid_energy_min | test | 15 | 14 | 12 | 3 | 2 | 0.54 |
| band_high_energy_min | train | 91 | 93 | 68 | 23 | 25 | 0.72 |
| band_high_energy_min | tune | 28 | 28 | 23 | 5 | 5 | 0.49 |
| band_high_energy_min | test | 15 | 17 | 11 | 4 | 6 | 0.49 |
| band_mid_energy_max | train | 91 | 78 | 64 | 27 | 14 | 0.74 |
| band_mid_energy_max | tune | 28 | 28 | 23 | 5 | 5 | 0.59 |
| band_mid_energy_max | test | 15 | 9 | 9 | 6 | 0 | 0.65 |
| band_mid_energy_mid | train | 91 | 81 | 65 | 26 | 16 | 0.70 |
| band_mid_energy_mid | tune | 28 | 28 | 21 | 7 | 7 | 0.51 |
| band_mid_energy_mid | test | 15 | 11 | 9 | 6 | 2 | 0.56 |

## Alarms the forest raises that the best single rule (total_band_mid) misses

Count: 25 windows (train 18, tune 2, test 5).
Five features with the highest median training percentile in these windows:

| Feature | Median training percentile |
|---|---:|
| band_low_energy_max | 100% |
| total_band_low | 100% |
| band_low_energy_mid | 99% |
| band_low_energy_min | 99% |
| band_mid_energy_min | 99% |

## How alike are the band-energy features?

Spearman correlation between the 9 band-energy features over all windows: median 0.88, lowest 0.80, highest 0.96.
Forest alarms with total_band_low, total_band_mid and total_band_high all above their tune 99th percentile: 40%.


## All 22 features, test split

| Feature | Rule alarms | Both | Forest only | Rule only |
|---|---:|---:|---:|---:|
| band_mid_energy_min | 14 | 12 | 3 | 2 |
| band_high_energy_min | 17 | 11 | 4 | 6 |
| band_low_energy_mid | 17 | 11 | 4 | 6 |
| total_band_low | 14 | 11 | 4 | 3 |
| total_band_mid | 11 | 10 | 5 | 1 |
| total_band_high | 13 | 10 | 5 | 3 |
| std_mid | 17 | 10 | 5 | 7 |
| band_low_energy_max | 14 | 10 | 5 | 4 |
| band_mid_energy_mid | 11 | 9 | 6 | 2 |
| band_mid_energy_max | 9 | 9 | 6 | 0 |
| band_high_energy_max | 11 | 9 | 6 | 2 |
| band_low_energy_min | 8 | 8 | 7 | 0 |
| band_high_energy_mid | 10 | 7 | 8 | 3 |
| total_std | 13 | 7 | 8 | 6 |
| std_min | 5 | 5 | 10 | 0 |
| std_max | 11 | 4 | 11 | 7 |
| skewness_min | 14 | 3 | 12 | 11 |
| skewness_mid | 14 | 1 | 14 | 13 |
| skewness_max | 22 | 0 | 15 | 22 |
| kurtosis_max | 37 | 0 | 15 | 37 |
| kurtosis_min | 14 | 0 | 15 | 14 |
| kurtosis_mid | 17 | 0 | 15 | 17 |
