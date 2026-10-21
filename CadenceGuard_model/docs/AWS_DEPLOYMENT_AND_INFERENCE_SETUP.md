# CadenceGuard Component C: Inference API & AWS Deployment Setup

**AquaGuard IoT-Enabled Early Warning System for Water Pump Infrastructure**  
*Component C — Predictive Maintenance Pipeline (Variant 3 Production Deployment)*

---

## 1. Executive Summary & Architectural Position

AquaGuard operates as a four-component pipeline designed to provide early warnings and remaining useful life predictions for National Water Supply and Drainage Board (NWSDB) water pumps:

```
┌─────────────────────────────────┐      ┌─────────────────────────────────┐
│ Component A1: Mechanical Sensor │      │ Component A2: Water Quality     │
│ (Vibration, Temp, Acoustic, I)  │      │ (pH, Turbidity, Flow, EC, WAI)  │
└────────────────┬────────────────┘      └────────────────┬────────────────┘
                 │ (MQTT)                                 │ (MQTT)
                 └──────────────┬─────────────────────────┘
                                ▼
        ┌─────────────────────────────────────────────────┐
        │ Component B: Data Fusion & Feature Engineering  │
        │ - 4-stream alignment (A1, A2, Weather, Logs)    │
        │ - Rolling statistics & lag correlation features │
        │ - Composite indices (WAI, Pump Stress Index)   │
        │ - Time-series storage: InfluxDB                 │
        └───────────────────────┬─────────────────────────┘
                                │ (Hourly 23-feature records)
                                ▼
        ┌─────────────────────────────────────────────────┐
        │ Component C: Predictive Maintenance (This API)  │
        │ - Stage 1: LSTM Autoencoder (Anomaly Detection) │
        │ - Stage 2: Transformer Regressor (RUL)          │
        │ - Stage 3: Random Forest (Failure Mode)         │
        └───────────────────────┬─────────────────────────┘
                                │ (Alerts, RUL, Failure Probs)
                                ▼
        ┌─────────────────────────────────────────────────┐
        │ Component D: Dashboard, Alerts & Field Ops UI   │
        └─────────────────────────────────────────────────┘
```

This document specifies the complete production serving layer for **Component C**: the containerized FastAPI wrapper (`inference_api.py`), integration with **Component B**, file selection strategy, and the target cloud deployment on **Amazon Web Services (AWS)**.

---

## 2. Model Selection: Why Only Variant 3 Winning Models?

### 2.1 The Decision: Deploying Variant 3 Winners Only
During research and ablation, 27 model configurations across 3 data variants were trained and benchmarked. For production deployment, **only the winning models of Variant 3 (Fully Fused, 23 features)** are deployed:

| Stage | Winning Architecture | Artifact Filename | Benchmark Score | Role in Production |
|---|---|---|---|---|
| **Stage 1** | **Plain LSTM Autoencoder** | `stage1_lstm_ae.pt` | ROC-AUC: **0.9960** (Threshold: 0.5852) | Detects unsupervised mechanical & chemical degradation on 24h healthy baselines. |
| **Stage 2** | **Transformer Regressor** | `stage2_transformer_reg.pt` | RMSE: **15.25 days** (Tolerance tie-breaker) | Predicts Remaining Useful Life ($y \in [0, 90]$ days) with self-attention across time. |
| **Stage 3** | **Random Forest Classifier** | `stage3_random_forest.joblib` | Macro-F1: **1.0000** (Accuracy Winner) | Classifies root cause (`Normal`, `Mechanical`, `Chemical`) with probability distribution. |

### 2.2 The Critical Prerequisite: `stage1_artifacts.joblib`
> [!IMPORTANT]
> The deep learning models (`.pt`) and Random Forest (`.joblib`) expect standardized data. The fitted **`StandardScaler`** is stored inside **`stage1_artifacts.joblib`**.  
> Deploying the `.pt` models without this file will cause models to receive unscaled raw sensor values, leading to erroneous predictions.

---

## 3. The Role of Jupyter Notebooks in Deployment

### 3.1 Are Notebooks Needed on AWS?
**No. Notebooks (`.ipynb`) must NOT be uploaded to AWS for model serving.**

* **Notebooks are for experimentation & audit:** They record exploratory data analysis (EDA), ablation runs, training loops, and validation curves.
* **Inference is self-contained:** The saved weight files (`.pt`, `.joblib`) and Python source code (`src/` and `inference_api.py`) contain everything required to serve predictions.
* **Format:** Keeping `.ipynb` files in the GitHub repository is standard practice. They do not need to be re-run on Google Colab unless you want to re-train the models with new datasets.

---

## 4. File Inventory: What to Include vs. Exclude

```
CadenceGuard_Deployment_Package/
├── Dockerfile                        <-- Container definition (CPU-optimized)
├── .dockerignore                     <-- Excludes dev/scratch/data artifacts
├── requirements.txt                  <-- Locked dependencies (FastAPI, PyTorch CPU, etc.)
├── inference_api.py                  <-- Production FastAPI application
│
├── outputs/variant3/models/          <-- Winning model weights ONLY
│   ├── stage1_artifacts.joblib       <-- CRITICAL: Contains StandardScaler & calibrated threshold
│   ├── stage1_lstm_ae.pt             <-- Stage 1 Winner
│   ├── stage2_transformer_reg.pt     <-- Stage 2 Winner
│   └── stage3_random_forest.joblib   <-- Stage 3 Winner
│
├── src/                              <-- Core ML architecture & configuration modules
│   ├── __init__.py
│   ├── config.py                     <-- Feature lists, constants (WINDOW_SIZE = 24)
│   ├── preprocessing.py              <-- Sliding window logic
│   ├── models/
│   │   ├── __init__.py
│   │   ├── torch_nets.py             <-- PyTorch PyTorch model class definitions
│   │   └── torch_train.py            <-- Contains RUL_SCALE constant (90.0)
│   └── stage3.py                     <-- Class index mappings
```

### Files Excluded from AWS Deployment:
* `data/*.csv`: Raw and synthetic training datasets (sensitive & large).
* `notebooks/*.ipynb`: Training and EDA notebooks.
* `outputs/variant1/` & `outputs/variant2/`: Sub-optimal ablation variants.
* `stage1_cnn_lstm_ae.pt`, `stage2_gru_reg.pt`, `stage3_shared_multitask.pt`: Losing candidates.
* `.venv/`, `__pycache__/`, `.git/`: Local environment files.

---

## 5. Component B Integration & Feature Contract

`inference_api.py` accepts the time-aligned and engineered features produced by Component B per the **133-Column Pump Monitoring Dataset Feature Dictionary** (128 numeric features for Variant 3 production serving + pump identifier and timestamps):

| Group | Field Category | Count | Example Features & Physical Meaning |
|---|---|---|---|
| **Group 1: Mechanical ($A_1$)** | Temperature & Accelerometer Metrics | 54 | `temp_c`, 3-axis accelerometer statistics (`accel_x_std`, `accel_x_kurtosis`, `accel_x_rms`, `crest_factor`, band energies), `ae_cps`, `mic_spectral_centroid_hz`, `current_rms_raw` |
| **Group 5: Core Mapped** | Mapped Physical Units | 3 | `vibration` (magnitude in $g$), `temperature` (casing °C), `current` (amperes) |
| **Group 6: Mechanical Rolling** | 1h & 6h Moving Stats | 12 | `vibration_roll_mean_6h`, `vibration_roll_std_6h`, `temperature_roll_mean_6h`, `current_roll_mean_6h` |
| **Group 2: Water Quality ($A_2$)** | Physical & Electrical Units | 28 | `pH`, `ph_mv`, `turbidity_ntu`, `turbidity_mv`, `conductivity`, `tds_ppm`, `flow_lpm`, calibration & valid flags |
| **Group 6: Water Rolling** | 1h & 6h Chemistry Stats | 16 | `pH_roll_mean_6h`, `turbidity_roll_mean_6h`, `conductivity_roll_mean_6h`, `tds_roll_mean_6h` |
| **Group 8: Water Indices** | Chemical Hostility | 3 | `water_aggression_index`, `wai_available`, `wai_components_used` |
| **Group 3: Weather Telemetry** | Ambient Meteorology | 4 | `rainfall_mm`, `temperature_max_c`, `temperature_min_c`, `humidity_mean_pct` |
| **Group 7: 24h Lag Features** | Delayed Catchment Variables | 3 | `rainfall_mm_lag_1d`, `pH_lag_1d`, `turbidity_lag_1d` |
| **Group 8: Health & Flags** | Operational Health | 5 | `pump_stress_index`, `psi_available`, `calibrated_inputs`, `placeholder_pump_id`, `weather_available` |

**Total Production Feature Vector Length**: **128 features** per timestep ($24 \times 128 = 3,072$ values per sliding evaluation window).
The API accepts flexible JSON payload formatting (including Pydantic model with extra-attribute tolerance or raw numerical matrix).

---

## 6. API Endpoints Specification

### 6.1 `GET /health`
* **Purpose:** Health check probe for AWS Application Load Balancer (ALB) and ECS Fargate.
* **Response:**
  ```json
  {
    "status": "healthy",
    "timestamp": "2026-10-13T06:17:30.292298+00:00",
    "models_loaded": true
  }
  ```

### 6.2 `GET /features`
* **Purpose:** Returns the exact feature list and sequence requirements for contract verification.
* **Response:**
  ```json
  {
    "total_features": 23,
    "window_size_hours": 24,
    "variant": "variant3",
    "feature_list": ["vibration_rms_g", "..."]
  }
  ```

### 6.3 `POST /predict/window`
* **Purpose:** Submits an exact 24-hour sequence window (24 records $\times$ 23 features) as a list of structured `ComponentBRecord` objects or a raw `[24, 23]` numerical matrix.
* **Example Response:**
  ```json
  {
    "pump_id": "PUMP_01",
    "evaluated_at": "2026-03-01T23:00:00",
    "active_variant": "Variant 3 (Fully Fused - 23 features)",
    "window_length_hours": 24,
    "overall_health": "Normal",
    "stage1_anomaly": {
      "model_name": "LSTM Autoencoder",
      "reconstruction_mse": 0.4415,
      "calibrated_threshold": 0.5852,
      "is_anomaly": false,
      "alert_level": "Normal"
    },
    "stage2_rul": {
      "model_name": "Transformer Regressor",
      "rul_days_predicted": 78.6,
      "urgency": "Healthy / Routine Monitoring"
    },
    "stage3_failure_mode": {
      "model_name": "Random Forest Classifier",
      "failure_mode_predicted": "Normal",
      "class_probabilities": {
        "Chemical": 0.0067,
        "Mechanical": 0.1267,
        "Normal": 0.8667
      }
    },
    "actionable_recommendations": {
      "status": "Healthy Operations",
      "description": "System operating within normal baseline parameters.",
      "checks": [
        "Maintain standard visual inspection routine",
        "Verify lubricant and oil levels at scheduled maintenance interval"
      ]
    }
  }
  ```

### 6.4 `POST /predict/records`
* **Purpose:** Accepts arbitrary chronological records (e.g., exported directly from an InfluxDB query). It validates that at least 24 records exist, automatically extracts the latest 24 hours, and returns predictions.

### 6.5 `POST /predict/stream`
* **Purpose:** Stateful sliding window for live MQTT forwarders. Pushes 1 reading at a time:
  * For readings 1–23: Returns `{"status": "buffering", "buffered_hours": N, "hours_remaining": 24 - N}`.
  * On the 24th reading: Automatically computes and returns the full multi-stage prediction.

---

## 7. Containerization Setup

### 7.1 Dockerfile Optimization
The provided `Dockerfile` uses `python:3.11-slim` and installs the **CPU-only PyTorch wheel** (`--index-url https://download.pytorch.org/whl/cpu`). This keeps the container image under **600 MB** (instead of > 3 GB with CUDA drivers) and ensures fast deployment to AWS.

### 7.2 Building and Running Locally
```bash
# Build the container image
docker build -t cadenceguard-api:latest .

# Run the container
docker run -d -p 8000:8000 --name cadenceguard cadenceguard-api:latest

# Verify health
curl http://localhost:8000/health
```

---

## 8. Target AWS Architecture & Deployment Guide

```mermaid
graph TD
    subgraph Edge & Data Layer
        A[Sensors A1 + A2] -->|MQTT| B[Component B Engine]
        Weather[Open-Meteo API] --> B
        B -->|Store Fused Features| Influx[InfluxDB Time-Series DB]
    end

    subgraph AWS Cloud Infrastructure
        Influx -->|HTTP POST 24h Window| ALB[Application Load Balancer / API Gateway]
        ALB -->|Forward /health & /predict| ECS[ECS Fargate Tasks / Docker Containers]
        
        subgraph Storage & Registry
            ECR[Amazon Elastic Container Registry] -.->|Pull Image| ECS
            S3[Amazon S3 Bucket] -.->|Model Checkpoints / Configs| ECS
        end

        subgraph Monitoring
            ECS -->|Metrics & Logs| CW[Amazon CloudWatch]
        end
    end

    subgraph Consumer Layer
        ECS -->|Prediction Payload| CompD[Component D: NWSDB Staff Dashboard]
    end
```

### 8.1 AWS Services Breakdown

| Service | Role | Cost Profile |
|---|---|---|
| **Amazon ECR** | Stores the private Docker container image. | ~$0.10 / month for storage |
| **AWS ECS (Fargate)** | Runs the serverless container (0.5 vCPU, 1 GB RAM). No EC2 instances to manage. | ~$15 – $25 / month |
| **Application Load Balancer (ALB)** | Provides HTTPS termination, public domain routing, and health checks on `/health`. | ~$18 – $22 / month |
| **Amazon S3** | Optional centralized backup for `.pt` and `.joblib` model weights. | < $0.05 / month |
| **Amazon CloudWatch** | Ingestion of container logs and error alarms. | Free Tier eligible |

### 8.2 Step-by-Step AWS Deployment Commands

#### Step 1: Authenticate with AWS and Create ECR Repository
```bash
aws configure
aws ecr create-repository --repository-name cadenceguard-api --region ap-south-1
```

#### Step 2: Tag and Push Docker Image to ECR
```bash
# Log in to ECR
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com

# Tag the local image
docker tag cadenceguard-api:latest <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/cadenceguard-api:latest

# Push image
docker push <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/cadenceguard-api:latest
```

#### Step 3: Create ECS Task Definition & Fargate Service
1. In the AWS Console, navigate to **Elastic Container Service (ECS)**.
2. Create a new Task Definition:
   * **Launch type:** AWS Fargate
   * **Task memory:** 1 GB, **Task CPU:** 0.5 vCPU
   * **Container Image:** `<ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/cadenceguard-api:latest`
   * **Port mapping:** `8000` (TCP)
   * **Health check path:** `/health`
3. Create an ECS Service attached to an **Application Load Balancer (ALB)** targeting port `8000`.

---

## 9. Verification & Troubleshooting

1. **Model Loading Failure on Startup:** Ensure `outputs/variant3/models/stage1_artifacts.joblib` exists in the container image. It is loaded inside the FastAPI lifespan handler.
2. **Dimension Mismatch Errors (422 HTTP):** The API requires `(24, 23)` dimensions. If Component B passes fewer than 24 timesteps, the API rejects the request with a descriptive validation error.
3. **Latency:** Average inference latency across all three winning models combined is **under 15 milliseconds per window** on a single CPU core.
