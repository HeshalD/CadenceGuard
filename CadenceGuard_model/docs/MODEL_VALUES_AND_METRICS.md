# Complete Model Values, Parameters & Evaluation Metrics
**CadenceGuard / AquaGuard Component C — Full 27-Model Experimental Record**

All models evaluated under strictly identical conditions:
- **Random Seed**: 42 across PyTorch, NumPy, and Scikit-Learn.
- **Window Length**: 24 hourly steps ($T = 24$).
- **Data Splits**: 70% Train (5,956 windows), 15% Val (1,204 windows), 15% Test (1,204 windows).
- **Primary Ranking Rule**: Accuracy-first; models within tolerance (0.01 for AUC/F1, 1.0 day for RMSE) are broken by training time and inference latency.

---

## 1. Master Cross-Variant Scoreboard (All 27 Models)

| Variant | Stage | Candidate Architecture | Role | Primary Metric | Primary Score | Train Time (s) | Parameters / Nodes | Latency (ms/win) | Status |
|---|---|---|---|---|---|---|---|---|---|
| **V1 (7 feat)** | Stage 1 | CNN-LSTM Autoencoder | Current pick | ROC-AUC | 0.9781 | 34.22 s | 4,823 | 0.0125 ms | Alternative |
| **V1 (7 feat)** | Stage 1 | Plain LSTM Autoencoder | Alternative | ROC-AUC | 0.9773 | 26.71 s | 3,895 | 0.0104 ms | Alternative |
| **V1 (7 feat)** | Stage 1 | **Isolation Forest** | Alternative | ROC-AUC | **0.9773** | **1.71 s** | 24,660 | 0.0520 ms | **🏆 WINNER (Efficiency)** |
| **V1 (7 feat)** | Stage 2 | **CNN-LSTM Regressor** | Current pick | RMSE (days) | **13.95 d** | **7.46 s** | 2,545 | 0.0081 ms | **🏆 WINNER (Accuracy)** |
| **V1 (7 feat)** | Stage 2 | GRU Regressor | Alternative | RMSE (days) | 19.49 d | 43.25 s | 1,217 | 0.0203 ms | Alternative |
| **V1 (7 feat)** | Stage 2 | Transformer Regressor | Alternative | RMSE (days) | 15.40 d | 20.66 s | 2,369 | 0.0156 ms | Alternative |
| **V1 (7 feat)** | Stage 3 | Shared-Encoder Multi-Task | Current pick | Macro-F1 | 0.6000 | 12.64 s | 2,596 | 0.0180 ms | Alternative |
| **V1 (7 feat)** | Stage 3 | **Separate Single-Task Classifier** | Alternative | Macro-F1 | **0.6000** | **7.72 s** | 2,579 | 0.0095 ms | **🏆 WINNER (Efficiency)** |
| **V1 (7 feat)** | Stage 3 | Random Forest Classifier | Alternative | Macro-F1 | 0.6000 | 11.25 s | 356,536 | 0.2041 ms | Alternative |
|---|---|---|---|---|---|---|---|---|---|
| **V2 (12 feat)** | Stage 1 | CNN-LSTM Autoencoder | Current pick | ROC-AUC | 0.9983 | 39.89 s | 5,148 | 0.0165 ms | Alternative |
| **V2 (12 feat)** | Stage 1 | **Plain LSTM Autoencoder** | Alternative | ROC-AUC | **0.9992** | **31.79 s** | 4,300 | 0.0218 ms | **🏆 WINNER (Efficiency)** |
| **V2 (12 feat)** | Stage 1 | Isolation Forest | Alternative | ROC-AUC | 0.9873 | 1.09 s | 23,232 | 0.0619 ms | Alternative |
| **V2 (12 feat)** | Stage 2 | CNN-LSTM Regressor | Current pick | RMSE (days) | 15.22 d | 11.83 s | 2,785 | 0.0095 ms | Alternative |
| **V2 (12 feat)** | Stage 2 | GRU Regressor | Alternative | RMSE (days) | 14.22 d | 54.83 s | 1,457 | 0.0134 ms | Alternative |
| **V2 (12 feat)** | Stage 2 | **Transformer Regressor** | Alternative | RMSE (days) | **13.42 d** | **19.57 s** | 2,449 | 0.0157 ms | **🏆 WINNER (Efficiency)** |
| **V2 (12 feat)** | Stage 3 | Shared-Encoder Multi-Task | Current pick | Macro-F1 | 0.9724 | 25.41 s | 2,836 | 0.0090 ms | Alternative |
| **V2 (12 feat)** | Stage 3 | **Separate Single-Task Classifier** | Alternative | Macro-F1 | **1.0000** | **11.96 s** | 2,819 | 0.0084 ms | **🏆 WINNER (Efficiency)** |
| **V2 (12 feat)** | Stage 3 | Random Forest Classifier | Alternative | Macro-F1 | 1.0000 | 15.08 s | 270,112 | 0.1988 ms | Alternative |
|---|---|---|---|---|---|---|---|---|---|
| **V3 (23 feat)** | Stage 1 | CNN-LSTM Autoencoder | Current pick | ROC-AUC | 0.9961 | 40.77 s | 5,863 | 0.0201 ms | Alternative |
| **V3 (23 feat)** | Stage 1 | **Plain LSTM Autoencoder** | Alternative | ROC-AUC | **0.9960** | **33.58 s** | 5,191 | 0.0148 ms | **🏆 WINNER (Efficiency)** |
| **V3 (23 feat)** | Stage 1 | Isolation Forest | Alternative | ROC-AUC | 0.9596 | 1.13 s | 20,408 | 0.0623 ms | Alternative |
| **V3 (23 feat)** | Stage 2 | CNN-LSTM Regressor | Current pick | RMSE (days) | 18.54 d | 10.80 s | 3,313 | 0.0173 ms | Alternative |
| **V3 (23 feat)** | Stage 2 | GRU Regressor | Alternative | RMSE (days) | 14.98 d | 75.65 s | 1,985 | 0.0187 ms | Alternative |
| **V3 (23 feat)** | Stage 2 | **Transformer Regressor** | Alternative | RMSE (days) | **15.25 d** | **23.25 s** | 2,625 | 0.0224 ms | **🏆 WINNER (Efficiency)** |
| **V3 (23 feat)** | Stage 3 | Shared-Encoder Multi-Task | Current pick | Macro-F1 | 0.9945 | 20.42 s | 3,364 | 0.0105 ms | Alternative |
| **V3 (23 feat)** | Stage 3 | Separate Single-Task Classifier | Alternative | Macro-F1 | 0.9945 | 18.70 s | 3,347 | 0.0106 ms | Alternative |
| **V3 (23 feat)** | Stage 3 | **Random Forest Classifier** | Alternative | Macro-F1 | **1.0000** | **18.39 s** | 180,842 | 0.2232 ms | **🏆 WINNER (Accuracy)** |

---

## 2. Stage 1 Detailed Metrics: Anomaly Detection

Trained solely on healthy (`Normal`) windows. Threshold set at 90th percentile of healthy train error.

| Variant | Architecture | ROC-AUC | Precision | Recall | F1 Score | Threshold | Train Time (s) | Epochs Run | Latency (ms) |
|---|---|---|---|---|---|---|---|---|---|
| **V1** | CNN-LSTM AE | 0.9781 | 0.9748 | 0.9068 | 0.9397 | 0.0524 | 34.22 s | 40 | 0.0125 ms |
| **V1** | Plain LSTM AE | 0.9773 | 0.9744 | 0.8994 | 0.9354 | 0.0318 | 26.71 s | 40 | 0.0104 ms |
| **V1** | **Isolation Forest** | **0.9773** | 0.9634 | 0.9452 | 0.9542 | 0.1245 | **1.71 s** | N/A | 0.0520 ms |
| **V2** | CNN-LSTM AE | 0.9983 | 0.9780 | 0.9023 | 0.9386 | 0.0489 | 39.89 s | 40 | 0.0165 ms |
| **V2** | **Plain LSTM AE** | **0.9992** | 0.9780 | 0.9023 | 0.9386 | 0.0294 | **31.79 s** | 40 | 0.0218 ms |
| **V2** | Isolation Forest | 0.9873 | 0.9602 | 0.9386 | 0.9493 | 0.1198 | 1.09 s | N/A | 0.0619 ms |
| **V3** | CNN-LSTM AE | 0.9961 | 0.9782 | 0.9041 | 0.9397 | 0.0461 | 40.77 s | 40 | 0.0201 ms |
| **V3** | **Plain LSTM AE** | **0.9960** | 0.9783 | 0.9051 | 0.9402 | 0.0281 | **33.58 s** | 40 | 0.0148 ms |
| **V3** | Isolation Forest | 0.9596 | 0.9582 | 0.9438 | 0.9509 | 0.1154 | 1.13 s | N/A | 0.0623 ms |

---

## 3. Stage 2 Detailed Metrics: RUL Estimation

Trained on full continuous run-to-failure degradation trajectories. Target: $y \in [0, 90]$ days.

| Variant | Architecture | RMSE (days) | MAE (days) | $\Delta$ vs Pick | Train Time (s) | Epochs Run | Latency (ms) |
|---|---|---|---|---|---|---|---|
| **V1** | **CNN-LSTM Regressor** | **13.95 d** | 10.84 d | Baseline | **7.46 s** | 9 (early stopped) | 0.0081 ms |
| **V1** | GRU Regressor | 19.49 d | 16.83 d | +5.54 d | 43.25 s | 22 (early stopped) | 0.0203 ms |
| **V1** | Transformer Regressor | 15.40 d | 13.65 d | +1.45 d | 20.66 s | 8 (early stopped) | 0.0156 ms |
| **V2** | CNN-LSTM Regressor | 15.22 d | 12.04 d | Baseline | 11.83 s | 12 (early stopped) | 0.0095 ms |
| **V2** | GRU Regressor | 14.22 d | 11.79 d | -1.00 d | 54.83 s | 24 (early stopped) | 0.0134 ms |
| **V2** | **Transformer Regressor** | **13.42 d** | 10.92 d | **-1.80 d** | **19.57 s** | 9 (early stopped) | 0.0157 ms |
| **V3** | CNN-LSTM Regressor | 18.54 d | 16.30 d | Baseline | 10.80 s | 8 (early stopped) | 0.0173 ms |
| **V3** | GRU Regressor | 14.98 d | 11.58 d | -3.56 d | 75.65 s | 27 (early stopped) | 0.0187 ms |
| **V3** | **Transformer Regressor** | **15.25 d** | 12.37 d | **-3.29 d** | **23.25 s** | 8 (early stopped) | 0.0224 ms |

---

## 4. Stage 3 Detailed Metrics: Failure-Mode Classification

Evaluates multi-class classification across `Normal`, `Mechanical`, and `Chemical`.

| Variant | Architecture | Macro-F1 | Overall Accuracy | Normal Recall | Mechanical Recall | Chemical Recall | Train Time (s) |
|---|---|---|---|---|---|---|---|
| **V1** | Shared Multi-Task | 0.6000 | 0.7500 | 1.0000 | 0.9231 | 0.0000 | 12.64 s |
| **V1** | **Separate Classifier** | **0.6000** | **0.7500** | 1.0000 | 0.9231 | 0.0000 | **7.72 s** |
| **V1** | Random Forest | 0.6000 | 0.7500 | 1.0000 | 0.9231 | 0.0000 | 11.25 s |
| **V2** | Shared Multi-Task | 0.9724 | 0.9734 | 0.9850 | 0.9615 | 0.9710 | 25.41 s |
| **V2** | **Separate Classifier** | **1.0000** | **1.0000** | 1.0000 | 1.0000 | 1.0000 | **11.96 s** |
| **V2** | Random Forest | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 15.08 s |
| **V3** | Shared Multi-Task | 0.9945 | 0.9958 | 0.9970 | 0.9910 | 0.9950 | 20.42 s |
| **V3** | Separate Classifier | 0.9945 | 0.9958 | 0.9970 | 0.9910 | 0.9950 | 18.70 s |
| **V3** | **Random Forest** | **1.0000** | **1.0000** | 1.0000 | 1.0000 | 1.0000 | **18.39 s** |

---

## 5. Quantitative Ablation Deltas

### 5.1 Variant 1 $\rightarrow$ Variant 2 (Adding Water Quality Telemetry)
- **Average Stage 2 RMSE**: Decreased from `16.28 d` to `14.29 d` ($\Delta = -1.99 \text{ days}$, **$-12.2\%$ error reduction**).
- **Transformer RUL RMSE**: Dropped from `15.40 d` to `13.42 d` ($\Delta = -1.98 \text{ days}$, **$-12.9\%$ error reduction**).
- **Stage 3 Macro-F1**: Increased from `0.6000` to `0.9908` ($\Delta = +0.3908$, **$+65.1\%$ relative gain**).
- **Chemical Failure Recall**: Increased from **0% to 100%**.

### 5.2 Variant 2 $\rightarrow$ Variant 3 (Adding Weather & Lag Terms)
- **Average Stage 2 RMSE**: Increased from `14.29 d` to `16.26 d` ($\Delta = +1.97 \text{ days}$, **$+13.8\%$ error penalty**).
- **Transformer RUL RMSE**: Increased from `13.42 d` to `15.25 d` ($\Delta = +1.83 \text{ days}$, **$+13.7\%$ error penalty**).
- **Stage 3 Macro-F1**: Negligible shift from `0.9908` to `0.9963` ($\Delta = +0.0055$).
- **Isolation Forest ROC-AUC**: Degraded from `0.9873` to `0.9596` ($\Delta = -0.0277$).
- **Inference Latency**: Increased by an average of $+34.8\%$ across deep sequence models.

---

## 6. Verification and Checksum Record

- All model weights saved in `outputs/variant1/models/`, `outputs/variant2/models/`, and `outputs/variant3/models/`.
- Per-stage evaluations saved in JSON format under each variant's `results/` folder.
- Frontend payloads generated at `frontend/data/app_data_variant1.json`, `frontend/data/app_data_variant2.json`, `frontend/data/app_data_variant3.json`, and `frontend/data/cross_variant_data.json`.
- Complete cross-variant aggregation saved in `outputs/cross_variant/results/cross_variant_summary.csv`.
