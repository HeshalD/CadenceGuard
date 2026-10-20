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

## Results from the bundled run (seed 42)

| Stage | Winner | Decided by |
|---|---|---|
| 1 | Isolation Forest | efficiency (all three tie at ROC-AUC 1.00; trains in ~0.2 s vs ~10 s) |
| 2 | Transformer Regressor | accuracy (RMSE ~24.6 d vs ~41-44 d) |
| 3 | Random Forest | accuracy (macro-F1 ~0.76 vs ~0.47) |

Read these with the caveats below - they are the most important part.

### Caveats

* **Stage 1 saturates.** On this synthetic data every candidate separates healthy from degrading behaviour
  essentially perfectly, so accuracy cannot discriminate and efficiency decides. Real sensor data will be noisier.
* **Stage 2.** The Transformer wins clearly, contrary to the literature-review expectation that transformers
  need more data than this. The recurrent models also stopped early after few epochs and score poorly, so part
  of the gap may be under-training/tuning rather than architecture. Re-test on real data.
* **Stage 3 - class imbalance.** The training split holds only **96 Mechanical** windows (vs 204 Chemical and
  4,648 Normal): the time-based split puts most of PUMP_02/04's failure period in val/test. Both neural
  classifiers consequently **never predict Mechanical**, and Random Forest copes better. More epochs did not
  change this. It also means the **multi-task vs single-task question is inconclusive** (both collapse identically).
* Training budget is deliberately small and CPU-friendly (40 epochs max, early stopping, small hidden sizes);
  no hyper-parameter search was done.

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
