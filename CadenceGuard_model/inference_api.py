"""
CadenceGuard / AquaGuard — Component C Inference API
=====================================================
REST API wrapper for serving real-time predictions from the Component C winning ML models:
  - Stage 1: LSTM Autoencoder (Anomaly Detection)
  - Stage 2: Transformer Regressor (Remaining Useful Life - RUL)
  - Stage 3: Random Forest Classifier (Failure Mode Identification)

Integrated with Component B (Data Fusion & Feature Engineering Pipeline):
  Ingests 23 time-aligned and engineered features across mechanical (A1),
  water quality (A2), environmental/weather, rolling statistics, and composite indices.
"""

from __future__ import annotations

import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import torch
from fastapi import FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from src import config
from src.models.torch_nets import LSTMAutoencoder, TransformerRegressor
from src.models.torch_train import RUL_SCALE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cadenceguard.api")

# ---------------------------------------------------------------------------
# Global Model Registry & State
# ---------------------------------------------------------------------------
VARIANT = "variant3"
FEATURE_COLS = config.FEATURE_COLS[VARIANT]
WINDOW_SIZE = config.WINDOW_SIZE_HOURS  # 24 hourly steps

models_state: Dict[str, Any] = {}

# Sliding window buffer for real-time stream ingestion per pump: pump_id -> deque(maxlen=24)
stream_buffers: Dict[str, deque] = {}

FAILURE_RECOMMENDATIONS = {
    "Normal": {
        "status": "Healthy Operations",
        "description": "System operating within normal baseline parameters.",
        "checks": [
            "Maintain standard visual inspection routine",
            "Verify lubricant and oil levels at scheduled maintenance interval",
        ],
    },
    "Mechanical": {
        "status": "Mechanical Wear / Impeller Cavitation",
        "description": (
            "Elevated vibration, acoustic, or current signatures detected. "
            "High risk of mechanical bearing wear or cavitation."
        ),
        "checks": [
            "Inspect pump bearings, shaft alignment, and mechanical couplings",
            "Check impeller clearance and examine casing for cavitation pitting",
            "Measure suction pressure and Net Positive Suction Head (NPSH)",
        ],
    },
    "Chemical": {
        "status": "Corrosion / Chemical Aggression",
        "description": (
            "Abnormal water aggression index, pH drift, or elevated turbidity detected. "
            "Indicates corrosive fluid interaction damaging internal seals and wet ends."
        ),
        "checks": [
            "Inspect mechanical seals and wet-end elastomeric components for chemical erosion",
            "Inspect upstream neutralization and chemical dosing systems",
            "Calibrate station pH, conductivity, and turbidity monitoring sensors",
        ],
    },
}


def compute_alert_level(anomaly_score: float, threshold: float, rul: Optional[float] = None) -> str:
    """Classifies system alert level according to CadenceGuard rules."""
    if anomaly_score < threshold:
        return "Normal"
    if (rul is not None and rul <= 7.0) or anomaly_score >= 20.0:
        return "Critical" if (rul is not None and rul <= 7.0) else "Warning"
    if anomaly_score >= 8.0 or (rul is not None and rul <= 20.0):
        return "Warning"
    return "Watch"


def compute_urgency(rul_days: float) -> str:
    """Human-readable urgency label based on predicted RUL."""
    if rul_days > 45.0:
        return "Healthy / Routine Monitoring"
    elif rul_days > 20.0:
        return "Elevated Monitoring Required"
    elif rul_days > 7.0:
        return "Schedule Maintenance Promptly"
    else:
        return "Critical: Immediate Maintenance Required"


def load_winning_models() -> Dict[str, Any]:
    """Loads the fitted scaler and Variant 3 winning models into memory."""
    v_dirs = config.get_variant_dirs(VARIANT)
    models_dir = v_dirs["models"]
    if not (models_dir / "stage1_artifacts.joblib").exists():
        # Fall back to outputs/models
        models_dir = config.MODELS_DIR

    logger.info(f"Loading Variant 3 winning models from: {models_dir}")

    # 1. Scaler, thresholds, and artifacts
    s1_artifacts = joblib.load(models_dir / "stage1_artifacts.joblib")
    scaler = s1_artifacts["scaler"]
    thresholds = s1_artifacts.get("thresholds", {})
    s1_threshold = float(thresholds.get("lstm_ae", 0.5852))

    # 2. Stage 1 Winner: Plain LSTM Autoencoder
    n_features = len(FEATURE_COLS)
    s1_model = LSTMAutoencoder(n_features=n_features)
    s1_path = models_dir / "stage1_lstm_ae.pt"
    s1_model.load_state_dict(torch.load(s1_path, map_location="cpu"))
    s1_model.eval()

    # 3. Stage 2 Winner: Transformer Regressor
    s2_model = TransformerRegressor(n_features=n_features)
    s2_path = models_dir / "stage2_transformer_reg.pt"
    s2_model.load_state_dict(torch.load(s2_path, map_location="cpu"))
    s2_model.eval()

    # 4. Stage 3 Winner: Random Forest Classifier
    rf_artifact = joblib.load(models_dir / "stage3_random_forest.joblib")
    s3_model = rf_artifact["model"]

    logger.info("All 3 stage winning models and scaler loaded successfully.")
    return {
        "scaler": scaler,
        "s1_threshold": s1_threshold,
        "s1_model": s1_model,
        "s2_model": s2_model,
        "s3_model": s3_model,
        "rf_classes": list(s3_model.classes_),
    }


# ---------------------------------------------------------------------------
# FastAPI Lifecycle & App Definition
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global models_state
    models_state = load_winning_models()
    yield
    models_state.clear()


app = FastAPI(
    title="CadenceGuard Predictive Maintenance API",
    description=(
        "Production Inference Service for AquaGuard Component C (Variant 3). "
        "Consumes 23 fused and engineered features from Component B and provides "
        "multi-stage predictions: Anomaly Detection (LSTM-AE), Remaining Useful Life (Transformer), "
        "and Failure Mode Classification (Random Forest)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic Schemas for Component B Data Ingestion
# ---------------------------------------------------------------------------
class ComponentBRecord(BaseModel):
    """
    Single hourly fused record produced by Component B.
    Contains all 23 Variant 3 features plus optional pump metadata.
    """
    timestamp: Optional[str] = Field(None, description="ISO timestamp of the reading")
    pump_id: Optional[str] = Field("PUMP_01", description="Pump identifier")

    # A1: Mechanical Telemetry
    vibration_rms_g: float = Field(..., description="Vibration root mean square (g)")
    vibration_peak_freq_hz: float = Field(..., description="Vibration peak frequency (Hz)")
    temperature_c: float = Field(..., description="Motor casing temperature (°C)")
    acoustic_level_db: float = Field(..., description="Acoustic sensor emission (dB)")
    current_draw_a: float = Field(..., description="Motor current draw (A)")
    vibration_rms_roll_mean_6h: float = Field(..., description="6-hour rolling mean of vibration RMS")
    vibration_rms_roll_std_6h: float = Field(..., description="6-hour rolling standard deviation of vibration RMS")

    # A2: Water Quality Telemetry
    ph: float = Field(..., description="Water pH level (0-14)")
    turbidity_ntu: float = Field(..., description="Water turbidity (NTU)")
    conductivity_us_cm: float = Field(..., description="Electrical conductivity (uS/cm)")
    flow_lmin: float = Field(..., description="Discharge flow rate (L/min)")
    water_aggression_index: float = Field(..., description="Composite chemical water aggression index")

    # Component B: Weather & Environmental Telemetry
    rainfall_mm: float = Field(..., description="Station rainfall intensity (mm)")
    humidity_pct: float = Field(..., description="Ambient relative humidity (%)")

    # Component B: Rolling & Lag Features
    turbidity_roll_mean_24h: float = Field(..., description="24-hour rolling mean turbidity")
    ph_roll_mean_24h: float = Field(..., description="24-hour rolling mean pH")
    rainfall_lag_24h: float = Field(..., description="24-hour lagged rainfall intensity")
    turbidity_lag_6h: float = Field(..., description="6-hour lagged turbidity")
    ph_lag_6h: float = Field(..., description="6-hour lagged pH")
    water_aggression_index_lag_24h: float = Field(..., description="24-hour lagged water aggression index")

    # Component B: Weather-conditioned Baselines & Health Indices
    turbidity_baseline_expected: float = Field(..., description="Rainfall-conditioned expected turbidity baseline")
    turbidity_deviation_from_baseline: float = Field(..., description="Deviation from expected turbidity")
    pump_stress_index: float = Field(..., description="Component B composite pump stress index")

    def to_feature_vector(self) -> List[float]:
        """Extracts the 23 features in the exact ordering expected by the model."""
        return [getattr(self, col) for col in FEATURE_COLS]


class WindowPredictionRequest(BaseModel):
    """
    Direct 24-hour window input.
    Can be provided as a list of 24 ComponentBRecord objects, OR
    as a raw matrix (24 rows x 23 features).
    """
    pump_id: str = Field("PUMP_01", description="Identifier for the pump under analysis")
    timestamp: Optional[str] = Field(None, description="Timestamp corresponding to the window's latest timestep")
    records: Optional[List[ComponentBRecord]] = Field(
        None,
        description="Exactly 24 hourly sequential Component B records (earliest to latest)",
    )
    matrix: Optional[List[List[float]]] = Field(
        None,
        description="Raw numerical matrix of shape [24, 23] in FEATURE_COLS order",
    )


class RecordsBatchRequest(BaseModel):
    """
    Accepts arbitrary sequential records from Component B or InfluxDB query.
    If >= 24 records are supplied, the latest 24 records are evaluated.
    """
    pump_id: str = Field("PUMP_01", description="Target pump ID")
    records: List[ComponentBRecord] = Field(
        ...,
        description="List of chronological records (at least 24 required for inference)",
    )


class StreamReadingRequest(BaseModel):
    """
    Stream ingestion endpoint for edge MQTT brokers or forwarders.
    Pushes 1 hourly record to an in-memory 24-step sliding buffer per pump.
    """
    pump_id: str = Field("PUMP_01", description="Pump identifier")
    record: ComponentBRecord = Field(..., description="Current hourly reading from Component B")


class Stage1Output(BaseModel):
    model_name: str = "LSTM Autoencoder"
    reconstruction_mse: float
    calibrated_threshold: float
    is_anomaly: bool
    alert_level: str  # Normal, Watch, Warning, Critical


class Stage2Output(BaseModel):
    model_name: str = "Transformer Regressor"
    rul_days_predicted: float
    urgency: str


class Stage3Output(BaseModel):
    model_name: str = "Random Forest Classifier"
    failure_mode_predicted: str  # Normal, Mechanical, Chemical
    class_probabilities: Dict[str, float]


class ComprehensivePredictionResponse(BaseModel):
    pump_id: str
    evaluated_at: str
    active_variant: str = "Variant 3 (Fully Fused - 23 features)"
    window_length_hours: int = 24
    overall_health: str
    stage1_anomaly: Stage1Output
    stage2_rul: Stage2Output
    stage3_failure_mode: Stage3Output
    actionable_recommendations: Dict[str, Any]


# ---------------------------------------------------------------------------
# Core Inference Runner
# ---------------------------------------------------------------------------
def execute_pipeline(
    raw_window_24x23: np.ndarray, pump_id: str, timestamp_str: Optional[str] = None
) -> ComprehensivePredictionResponse:
    """
    Runs the 3 winning models on an unscaled (24, 23) feature array.
    """
    if raw_window_24x23.shape != (WINDOW_SIZE, len(FEATURE_COLS)):
        raise ValueError(
            f"Input window must have shape ({WINDOW_SIZE}, {len(FEATURE_COLS)}). "
            f"Received {raw_window_24x23.shape}."
        )

    scaler = models_state["scaler"]
    s1_threshold = models_state["s1_threshold"]
    s1_model = models_state["s1_model"]
    s2_model = models_state["s2_model"]
    s3_model = models_state["s3_model"]
    rf_classes = models_state["rf_classes"]

    # 1. Scale window using the trained StandardScaler
    scaled_window = scaler.transform(raw_window_24x23)  # shape (24, 23)
    X_seq = np.expand_dims(scaled_window.astype(np.float32), axis=0)  # shape (1, 24, 23)
    X_flat = X_seq.reshape(1, -1)  # shape (1, 24*23 = 552)

    # 2. Stage 1: LSTM Autoencoder Anomaly Scoring
    with torch.no_grad():
        x_tensor = torch.from_numpy(X_seq)
        recon = s1_model(x_tensor)
        s1_score = float(torch.mean((recon - x_tensor) ** 2).item())

    is_anomaly = s1_score >= s1_threshold

    # 3. Stage 2: Transformer RUL Prediction
    with torch.no_grad():
        norm_rul = s2_model(x_tensor).item()
        rul_days = float(np.clip(norm_rul * RUL_SCALE, 0.0, 90.0))

    alert_level = compute_alert_level(s1_score, s1_threshold, rul=rul_days)
    urgency_label = compute_urgency(rul_days)

    # 4. Stage 3: Random Forest Failure Mode Classification
    rf_pred_label = str(s3_model.predict(X_flat)[0])
    rf_probs = s3_model.predict_proba(X_flat)[0]
    class_probs = {cls_name: round(float(prob), 4) for cls_name, prob in zip(rf_classes, rf_probs)}

    rec_info = FAILURE_RECOMMENDATIONS.get(
        rf_pred_label, FAILURE_RECOMMENDATIONS["Normal"]
    )

    eval_time = timestamp_str or datetime.now(timezone.utc).isoformat()

    return ComprehensivePredictionResponse(
        pump_id=pump_id,
        evaluated_at=eval_time,
        overall_health=alert_level,
        stage1_anomaly=Stage1Output(
            reconstruction_mse=round(s1_score, 4),
            calibrated_threshold=round(s1_threshold, 4),
            is_anomaly=is_anomaly,
            alert_level=alert_level,
        ),
        stage2_rul=Stage2Output(
            rul_days_predicted=round(rul_days, 2),
            urgency=urgency_label,
        ),
        stage3_failure_mode=Stage3Output(
            failure_mode_predicted=rf_pred_label,
            class_probabilities=class_probs,
        ),
        actionable_recommendations=rec_info,
    )


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------
@app.get("/", tags=["General"])
def root():
    """Service status and component role."""
    return {
        "service": "CadenceGuard Component C Predictive Maintenance API",
        "description": "Consumes 23 fused time-series features from Component B to predict anomaly, RUL, and failure mode.",
        "active_variant": "variant3",
        "winning_models": {
            "stage1": "LSTM Autoencoder (Anomaly Detection)",
            "stage2": "Transformer Regressor (RUL Estimation)",
            "stage3": "Random Forest Classifier (Failure Mode Classification)",
        },
        "docs_url": "/docs",
        "health_check": "/health",
    }


@app.get("/health", tags=["General"])
def health_check():
    """Health probe for AWS ALB / ECS Target Group."""
    is_ready = bool(models_state and "scaler" in models_state)
    return {
        "status": "healthy" if is_ready else "initializing",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "models_loaded": is_ready,
    }


@app.get("/features", tags=["Component B Interface"])
def get_expected_features():
    """Returns the ordered list of 23 features expected from Component B."""
    return {
        "total_features": len(FEATURE_COLS),
        "window_size_hours": WINDOW_SIZE,
        "variant": VARIANT,
        "feature_list": FEATURE_COLS,
    }


@app.post(
    "/predict/window",
    response_model=ComprehensivePredictionResponse,
    tags=["Prediction"],
    summary="Predict using a 24-hour sequence window",
)
def predict_window(request: WindowPredictionRequest):
    """
    Submits a full 24-hour window (24 sequential hourly readings x 23 features).
    Accepts either a list of 24 structured ComponentBRecord objects or a raw 24x23 matrix.
    """
    if request.matrix is not None:
        arr = np.array(request.matrix, dtype=np.float32)
    elif request.records is not None:
        if len(request.records) != WINDOW_SIZE:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Expected exactly {WINDOW_SIZE} sequential records. Received {len(request.records)}.",
            )
        arr = np.array([r.to_feature_vector() for r in request.records], dtype=np.float32)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'records' (24 ComponentBRecord items) or 'matrix' ([24, 23] float array) must be provided.",
        )

    if arr.shape != (WINDOW_SIZE, len(FEATURE_COLS)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Matrix dimensions must be ({WINDOW_SIZE}, {len(FEATURE_COLS)}). Received {arr.shape}.",
        )

    try:
        return execute_pipeline(arr, pump_id=request.pump_id, timestamp_str=request.timestamp)
    except Exception as e:
        logger.error(f"Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post(
    "/predict/records",
    response_model=ComprehensivePredictionResponse,
    tags=["Prediction"],
    summary="Predict from arbitrary chronological Component B records",
)
def predict_records(request: RecordsBatchRequest):
    """
    Consumes a chronological batch of records (e.g., exported from InfluxDB).
    Extracts the most recent 24 hourly records to formulate the prediction window.
    """
    n_rec = len(request.records)
    if n_rec < WINDOW_SIZE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"At least {WINDOW_SIZE} hourly records are required to form a sequence window. Received {n_rec}.",
        )

    latest_24 = request.records[-WINDOW_SIZE:]
    arr = np.array([r.to_feature_vector() for r in latest_24], dtype=np.float32)
    latest_ts = latest_24[-1].timestamp

    try:
        return execute_pipeline(arr, pump_id=request.pump_id, timestamp_str=latest_ts)
    except Exception as e:
        logger.error(f"Inference error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/stream", tags=["Streaming Ingestion"])
def stream_single_reading(request: StreamReadingRequest):
    """
    Stateful stream ingestion endpoint for MQTT subscribers / edge forwarders.
    Pushes a single hourly reading into an in-memory buffer for `pump_id`.
    When the buffer reaches 24 readings, automatic multi-stage inference is returned.
    """
    pump_id = request.pump_id
    if pump_id not in stream_buffers:
        stream_buffers[pump_id] = deque(maxlen=WINDOW_SIZE)

    buf = stream_buffers[pump_id]
    buf.append(request.record)

    buffered_count = len(buf)
    if buffered_count < WINDOW_SIZE:
        return {
            "pump_id": pump_id,
            "status": "buffering",
            "buffered_hours": buffered_count,
            "hours_remaining_until_first_prediction": WINDOW_SIZE - buffered_count,
            "message": f"Collected {buffered_count}/{WINDOW_SIZE} hourly readings. Awaiting full 24h window.",
        }

    # Buffer is full with 24 readings -> run inference
    arr = np.array([r.to_feature_vector() for r in buf], dtype=np.float32)
    prediction = execute_pipeline(arr, pump_id=pump_id, timestamp_str=request.record.timestamp)
    return {
        "pump_id": pump_id,
        "status": "ready",
        "buffered_hours": WINDOW_SIZE,
        "prediction": prediction,
    }


@app.delete("/predict/stream/{pump_id}", tags=["Streaming Ingestion"])
def clear_stream_buffer(pump_id: str):
    """Resets the streaming buffer for a specific pump."""
    if pump_id in stream_buffers:
        stream_buffers[pump_id].clear()
        return {"status": "cleared", "pump_id": pump_id}
    return {"status": "not_found", "pump_id": pump_id}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("inference_api:app", host="0.0.0.0", port=8000, reload=True)
