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


FEATURE_COLS = {
    "variant1": [
        "vibration_rms_g",
        "vibration_peak_freq_hz",
        "temperature_c",
        "acoustic_level_db",
        "current_draw_a",
        "vibration_rms_roll_mean_6h",
        "vibration_rms_roll_std_6h",
    ],
    "variant2": [
        "vibration_rms_g",
        "vibration_peak_freq_hz",
        "temperature_c",
        "acoustic_level_db",
        "current_draw_a",
        "vibration_rms_roll_mean_6h",
        "vibration_rms_roll_std_6h",
        "ph",
        "turbidity_ntu",
        "conductivity_us_cm",
        "flow_lmin",
        "water_aggression_index",
    ],
    "variant3": [
        "vibration_rms_g",
        "vibration_peak_freq_hz",
        "temperature_c",
        "acoustic_level_db",
        "current_draw_a",
        "vibration_rms_roll_mean_6h",
        "vibration_rms_roll_std_6h",
        "ph",
        "turbidity_ntu",
        "conductivity_us_cm",
        "flow_lmin",
        "water_aggression_index",
        "rainfall_mm",
        "humidity_pct",
        "turbidity_roll_mean_24h",
        "ph_roll_mean_24h",
        "rainfall_lag_24h",
        "turbidity_lag_6h",
        "ph_lag_6h",
        "water_aggression_index_lag_24h",
        "turbidity_baseline_expected",
        "turbidity_deviation_from_baseline",
        "pump_stress_index",
    ],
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
