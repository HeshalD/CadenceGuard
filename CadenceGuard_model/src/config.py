"""
Central configuration for the AquaGuard Component C model-comparison project.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
MODELS_DIR = OUTPUTS_DIR / "models"
RESULTS_DIR = OUTPUTS_DIR / "results"
FIGURES_DIR = OUTPUTS_DIR / "figures"
FRONTEND_DATA_DIR = PROJECT_ROOT / "frontend" / "data"
FRONTEND_DATA_PATH = FRONTEND_DATA_DIR / "app_data.json"

for d in (MODELS_DIR, RESULTS_DIR, FIGURES_DIR, FRONTEND_DATA_DIR):
    d.mkdir(parents=True, exist_ok=True)

DATA_FILES = {
    "variant1": DATA_DIR / "variant1_mechanical_only.csv",
    "variant2": DATA_DIR / "variant2_mechanical_water_quality.csv",
    "variant3": DATA_DIR / "variant3_fully_fused.csv",
    "full": DATA_DIR / "aquaguard_fused_dataset_full.csv",
}

VARIANTS = ["variant1", "variant2", "variant3"]
ACTIVE_VARIANT = "variant3"

CROSS_VARIANT_DIR = OUTPUTS_DIR / "cross_variant"
CROSS_RESULTS_DIR = CROSS_VARIANT_DIR / "results"
CROSS_FIGURES_DIR = CROSS_VARIANT_DIR / "figures"
for d in (CROSS_RESULTS_DIR, CROSS_FIGURES_DIR):
    d.mkdir(parents=True, exist_ok=True)


def get_variant_dirs(variant: str = "variant3") -> dict[str, Path]:
    base = OUTPUTS_DIR / variant
    models_dir = base / "models"
    results_dir = base / "results"
    figures_dir = base / "figures"
    for d in (models_dir, results_dir, figures_dir):
        d.mkdir(parents=True, exist_ok=True)
    return {
        "base": base,
        "models": models_dir,
        "results": results_dir,
        "figures": figures_dir,
    }


# ---------------------------------------------------------------------------
# Feature Column Definitions (Derived from 133-Column Feature Dictionary)
# ---------------------------------------------------------------------------
_A1_MECHANICAL_COLS = [
    # Temperature (1)
    "temp_c",
    # Accelerometer X-axis (14)
    "accel_x_mean", "accel_x_variance", "accel_x_std", "accel_x_skewness", "accel_x_kurtosis",
    "accel_x_rms", "accel_x_rss", "accel_x_ss", "accel_x_shape_factor", "accel_x_impulse_factor",
    "accel_x_crest_factor", "accel_x_band_low_energy", "accel_x_band_mid_energy", "accel_x_band_high_energy",
    # Accelerometer Y-axis (14)
    "accel_y_mean", "accel_y_variance", "accel_y_std", "accel_y_skewness", "accel_y_kurtosis",
    "accel_y_rms", "accel_y_rss", "accel_y_ss", "accel_y_shape_factor", "accel_y_impulse_factor",
    "accel_y_crest_factor", "accel_y_band_low_energy", "accel_y_band_mid_energy", "accel_y_band_high_energy",
    # Accelerometer Z-axis (14)
    "accel_z_mean", "accel_z_variance", "accel_z_std", "accel_z_skewness", "accel_z_kurtosis",
    "accel_z_rms", "accel_z_rss", "accel_z_ss", "accel_z_shape_factor", "accel_z_impulse_factor",
    "accel_z_crest_factor", "accel_z_band_low_energy", "accel_z_band_mid_energy", "accel_z_band_high_energy",
    # Acoustic Emission (5)
    "ae_cps", "ae_threshold_used", "ae_band_low", "ae_band_mid", "ae_band_high",
    # Microphone Audio (4)
    "mic_band_low", "mic_band_mid", "mic_band_high", "mic_spectral_centroid_hz",
    # Current ADC counts (2)
    "current_rms_raw", "current_mean_raw",
]

_CORE_MAPPED_COLS = [
    "vibration",
    "temperature",
    "current",
]

_MECH_ROLLING_COLS = [
    "vibration_roll_mean_1h", "vibration_roll_std_1h", "vibration_roll_mean_6h", "vibration_roll_std_6h",
    "temperature_roll_mean_1h", "temperature_roll_std_1h", "temperature_roll_mean_6h", "temperature_roll_std_6h",
    "current_roll_mean_1h", "current_roll_std_1h", "current_roll_mean_6h", "current_roll_std_6h",
]

# Variant 1: Mechanical Only (69 features)
_V1_COLS = _A1_MECHANICAL_COLS + _CORE_MAPPED_COLS + _MECH_ROLLING_COLS

_A2_WATER_QUALITY_COLS = [
    # Window metadata (2)
    "window_s", "samples",
    # Raw ADC and millivolt counts (10)
    "ph_raw", "ph_mv", "ph_n",
    "turbidity_raw", "turbidity_mv", "turbidity_n",
    "tds_raw", "tds_mv", "tds_n",
    "flow_pulses",
    # Calibrated physical units (8)
    "ph", "pH",
    "turbidity_ntu", "turbidity",
    "tds_ppm", "tds",
    "conductivity",
    "flow_lpm",
    # Validation and calibration flags (8)
    "ph_valid", "ph_calibrated",
    "turbidity_valid", "turbidity_calibrated",
    "tds_valid", "tds_calibrated",
    "flow_valid", "flow_calibrated",
]

_WATER_ROLLING_COLS = [
    "pH_roll_mean_1h", "pH_roll_std_1h", "pH_roll_mean_6h", "pH_roll_std_6h",
    "turbidity_roll_mean_1h", "turbidity_roll_std_1h", "turbidity_roll_mean_6h", "turbidity_roll_std_6h",
    "conductivity_roll_mean_1h", "conductivity_roll_std_1h", "conductivity_roll_mean_6h", "conductivity_roll_std_6h",
    "tds_roll_mean_1h", "tds_roll_std_1h", "tds_roll_mean_6h", "tds_roll_std_6h",
]

_WATER_INDEX_COLS = ["water_aggression_index", "wai_available", "wai_components_used"]

# Variant 2: Mechanical + Water Quality (116 features)
_V2_COLS = _V1_COLS + _A2_WATER_QUALITY_COLS + _WATER_ROLLING_COLS + _WATER_INDEX_COLS

_WEATHER_COLS = [
    "rainfall_mm",
    "temperature_max_c",
    "temperature_min_c",
    "humidity_mean_pct",
]

_LAG_COLS = [
    "rainfall_mm_lag_1d",
    "pH_lag_1d",
    "turbidity_lag_1d",
]

_REMAINING_GROUP8_COLS = [
    "pump_stress_index",
    "psi_available",
    "calibrated_inputs",
    "placeholder_pump_id",
    "weather_available",
]

# Variant 3: Fully Fused (128 features)
_V3_COLS = _V2_COLS + _WEATHER_COLS + _LAG_COLS + _REMAINING_GROUP8_COLS

FEATURE_COLS = {
    "variant1": _V1_COLS,
    "variant2": _V2_COLS,
    "variant3": _V3_COLS,
}

VARIANT_LABELS = {
    "variant1": "Variant 1 - Mechanical Only (A1)",
    "variant2": "Variant 2 - Mechanical + Water Quality (A1 + A2)",
    "variant3": "Variant 3 - Fully Fused (A1 + A2 + Weather + Component B features)",
}

FAILURE_MODE_CLASSES = ["Normal", "Mechanical", "Chemical"]

WINDOW_SIZE_HOURS = 24

ALERT_LEVELS = ["Normal", "Watch", "Warning", "Critical"]
ALERT_THRESHOLD_PERCENTILES = [0, 90, 97, 99.5]

RANDOM_STATE = 42

# ---------------------------------------------------------------------------
# The candidate models under comparison at each stage. "current_pick" marks
# the architecture named in the Component C technical procedure / lit review
# as the baseline design; the other two are the alternatives being tested
# against it. See README.md for the citation-backed reasoning behind each.
# ---------------------------------------------------------------------------
STAGE1_MODELS = ["cnn_lstm_ae", "lstm_ae", "isolation_forest"]
STAGE1_CURRENT_PICK = "cnn_lstm_ae"

STAGE2_MODELS = ["cnn_lstm_reg", "gru_reg", "transformer_reg"]
STAGE2_CURRENT_PICK = "cnn_lstm_reg"

STAGE3_MODELS = ["shared_multitask", "separate_classifier", "random_forest"]
STAGE3_CURRENT_PICK = "shared_multitask"

STAGE_MODEL_LABELS = {
    "cnn_lstm_ae": "CNN-LSTM Autoencoder",
    "lstm_ae": "Plain LSTM Autoencoder",
    "isolation_forest": "Isolation Forest",
    "cnn_lstm_reg": "CNN-LSTM Regressor",
    "gru_reg": "GRU Regressor",
    "transformer_reg": "Transformer Regressor",
    "shared_multitask": "Shared-Encoder Multi-Task (RUL + Classification)",
    "separate_classifier": "Separate Single-Task Classifier",
    "random_forest": "Random Forest Classifier",
}

# Small, CPU-friendly training budget - this is a final-year prototype on a
# laptop CPU, not a production training run (see Component C doc, Section 9).
TORCH_EPOCHS = 40
TORCH_PATIENCE = 6
TORCH_BATCH_SIZE = 64
TORCH_LR = 1e-3
