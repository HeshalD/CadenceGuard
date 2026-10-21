# AquaGuard - Component C: Comparative Model Analysis

Trains and compares **three candidate models for each of Component C's three stages (9 models total)**,
scores them with the evaluation metrics from the Component C technical procedure plus efficiency measures,
and selects the **most accurate - and where accuracy ties, the most efficient - model for each stage**.
A Streamlit dashboard presents all of it.

> **Data note.** Everything runs on **synthetic Phase-A rehearsal data** (4 pumps, 90 days, hourly) shaped like
> Component B's real hand-off. Maintenance-log-derived features are excluded from training. Treat the results as a
> demonstration of the *method and pipeline*, not as final model performance on real NWSDB pumps.

## Candidates

| Stage | Candidate | Role | Why it is tested |
|---|---|---|---|
| 1 Anomaly detection | CNN-LSTM Autoencoder | **current pick** | Documented design |
| | Plain LSTM Autoencoder | alternative | Ablation: does the CNN front-end help? |
| | Isolation Forest | alternative | Classical baseline: is deep learning necessary? |
| 2 RUL estimation | CNN-LSTM Regressor | **current pick** | Same backbone as Stage 1 |
| | GRU Regressor | alternative | Fewer parameters - does speed cost accuracy? |
| | Transformer Regressor | alternative | Literature says it needs lots of data - stress test |
| 3 Failure mode | Shared-Encoder Multi-Task | **current pick** | Joint RUL + classification training |
| | Separate Single-Task Classifier | alternative | Same backbone, no RUL head - isolates the effect of sharing |
| | Random Forest | alternative | Classical baseline on the flattened window |

## Metrics

| Stage | Primary (ranking) metric | Also reported |
|---|---|---|
| 1 | ROC-AUC | precision, recall, F1 |
| 2 | RMSE (days) | MAE |
| 3 | macro-F1 | accuracy, confusion matrix, per-class report |
| All | - | training time, parameter / tree-node count, inference latency per window, epochs run |

**Selection rule:** best primary metric wins. Candidates within a tolerance of the best (0.01 for AUC/F1,
1 day for RMSE) are *tied on accuracy*; the tie is broken by lowest training time, then inference latency
(`src/selection.py`).

## Results from the Full Multi-Variant Run (133-Feature Dictionary)

| Variant | Stage 1 (Anomaly Detection) | Stage 2 (RUL Estimation) | Stage 3 (Failure-Mode Classification) |
|---|---|---|---|
| **Variant 1 (Mechanical, 69 feat)** | **Plain LSTM AE** (AUC 0.987, 33.0s) | **CNN-LSTM Regressor** (RMSE 15.74d, 7.6s) | **Separate Classifier** (Macro-F1 0.60, 7.4s) |
| **Variant 2 (Mech + Water, 116 feat)** | **Plain LSTM AE** (AUC 1.000, 50.5s) | **CNN-LSTM Regressor** (RMSE 13.38d, 23.3s) | **Shared Multi-Task** (Macro-F1 1.00, 22.3s) |
| **Variant 3 (Fully Fused, 128 feat)** | **Plain LSTM AE** (AUC 1.000, 29.0s) | **Transformer Regressor** (RMSE 15.65d, 57.3s) | **Separate Classifier** (Macro-F1 1.00, 18.0s) |

### Key Cross-Variant Insights:
* **The Mechanical Blindspot ($V_1 \rightarrow V_2$):** In Variant 1, all Stage 3 models plateau at 0.600 Macro-F1 because mechanical telemetry cannot identify internal chemical corrosion until late physical failure. Adding water quality features elevates Macro-F1 to **1.000** and lowers Stage 2 RUL RMSE from 15.74d to **13.38d** (-15.0% error reduction).
* **The Dimensionality Trap ($V_2 \rightarrow V_3$):** Adding 12 external weather and lag features in Variant 3 introduces temporal lag smoothing and collinearity, increasing average Stage 2 RUL error by **+22.2% (+3.42 days)** with zero diagnostic gain in Stage 3. **Variant 2 represents the optimal operational configuration.**
* Full experimental details and tables are documented in `docs/MODEL_VALUES_AND_METRICS.md` and `docs/CROSS_VARIANT_ABLATION_REPORT.md`.

## Project layout

```
aquaguard_componentC/
├── data/                  Synthetic datasets + generate_dataset.py (seeded, reproducible)
├── notebooks/             01 data exploration, 02-04 per-stage comparisons, 05 final selection
├── src/
│   ├── config.py          Paths, feature lists, candidate lists, training budget
│   ├── preprocessing.py   Scaling + 24 h sliding windows (sequence and flattened forms)
│   ├── models/            torch_nets.py (architectures), torch_train.py (shared training loop), classical.py
│   ├── stage1.py stage2.py stage3.py   Train + evaluate the 3 candidates of each stage
│   ├── selection.py       Accuracy-then-efficiency winner rule
│   ├── comparison.py      Runs everything, writes outputs/results
│   ├── figures.py         Comparison figures + full-timeline scoring with the winners
│   ├── frontend_scoring.py Lightweight winning-model scoring helpers
│   └── export_frontend_data.py  Writes the browser-ready pump payload
├── frontend/app.py        Streamlit dashboard
├── frontend/customer.html Customer-facing dashboard template
├── frontend/data/app_data.json  Precomputed frontend payload
├── outputs/               models/ results/ figures/  (pre-generated)
├── run_pipeline.py        One command to regenerate everything
└── requirements.txt
```

## Running it (VS Code)

```bash
# 1. open the folder in VS Code, then in the integrated terminal:
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. (optional) regenerate every model, result and figure - about 2 minutes on a laptop CPU
python run_pipeline.py

# Or refresh only the browser-ready payload from existing saved models
python -m src.export_frontend_data

# 3. launch the dashboard (opens at http://localhost:8501)
streamlit run frontend/app.py
```

Notebooks: open any file in `notebooks/` and choose the `.venv` kernel. They already contain executed output.
Notebooks 02-04 retrain their stage (~10-40 s each); notebook 05 reads the saved results.
Every entry point is seeded, so results are identical wherever you run them.

To regenerate the dataset: `python data/generate_dataset.py` (then re-run the pipeline).

## Notes on the implementation

* All candidates receive the **same input** (a scaled 24 h window of Variant 3 features), so the comparison tests
  architecture, not data preparation. Stages are compared independently; they are not chained into one model.
* Neural models are intentionally small, per the Component C document's own guidance that CPU training is
  sufficient at this scale.
* Pump timelines are cut at failure, as in a real run-to-failure log; each pump gets its own 70/15/15 time split.
* The customer and technical frontend views consume `frontend/data/app_data.json`; model inference runs during
  `python run_pipeline.py` or `python -m src.export_frontend_data`, not during page rendering.
