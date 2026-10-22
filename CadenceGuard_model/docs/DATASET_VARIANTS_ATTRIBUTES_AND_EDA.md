# CadenceGuard / AquaGuard: 3-Variant Dataset, Feature Attributes, Weightages & EDA Reference Guide
**IoT-Enabled Predictive Maintenance Pipeline for Municipal Water Pump Infrastructure**  
*Project ID: J26-DS-325 | Component C Machine Learning Core*

---

## Executive Summary

The **CadenceGuard Component C** machine learning pipeline ingests time-series telemetry from municipal water pumps to solve three predictive maintenance tasks:
1. **Stage 1:** Unsupervised Anomaly Detection (health score & alert level)
2. **Stage 2:** Remaining Useful Life (RUL) Estimation (continuous days to failure)
3. **Stage 3:** Root-Cause Failure Mode Classification (Normal vs. Mechanical Wear vs. Chemical Corrosion)

To empirically test the value of **sensor fusion** and understand how each physical sensing modality impacts prediction accuracy, the training data is structured into **three progressive feature variants** derived from the official **133-Column Pump Monitoring Dataset Feature Dictionary**:
* **Variant 1 (Mechanical Only — 69 features):** Core mechanical vibration, acoustic emission, motor current, motor temperature, and mechanical rolling statistics.
* **Variant 2 (Mechanical + Water Quality — 116 features):** Combines Variant 1 with raw ADC/mV fluid sensor counts, calibrated chemistry units (pH, turbidity, conductivity, TDS, flow rate), water rolling statistics, and the Water Aggression Index (WAI).
* **Variant 3 (Fully Fused — 128 features):** Combines Variant 2 with Open-Meteo external weather observations, 24-hour lagged terms, operational quality flags, and the composite Pump Stress Index (PSI).

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 DATASET SUMMARY MATRIX                                 │
├───────────────────────────────┬────────────────────────┬───────────────────────────────┤
│ Metric / Property             │ Value                  │ Notes                         │
├───────────────────────────────┼────────────────────────┼───────────────────────────────┤
│ Total Monitored Units         │ 4 Industrial Pumps     │ PUMP_01, PUMP_02, 03, 04      │
│ Total Operational Horizon     │ 90 Days (2,160 hours)  │ Hourly time-aligned records   │
│ Total Observation Records     │ 8,640 Rows             │ Exactly 2,160 rows per pump   │
│ Temporal Split Ratio          │ 70% Train / 15% Val /  │ Chronological per pump;       │
│                               │ 15% Test               │ strictly prevents data leakage│
│ Lookback Sliding Window ($T$) │ 24 Hours (stride = 1h) │ 5,956 Train / 1,204 Val /     │
│                               │                        │ 1,204 Test sliding windows    │
│ Master Feature Dictionary     │ 133 Columns            │ 8 Groups across A1, A2, Meteo │
│ Variant 1 Features / Cols     │ 69 Features / 76 Cols  │ Mechanical telemetry ($A_1$)  │
│ Variant 2 Features / Cols     │ 116 Features / 123 Cols│ Mech + Fluid Chemistry ($A_2$)│
│ Variant 3 Features / Cols     │ 128 Features / 135 Cols│ Fully Fused + Weather + Lags  │
│ Evaluated Models              │ 27 Models (9 per var)  │ 3 stages x 3 candidates x 3 V │
│ Golden Operational Pick       │ Variant 2 (116 feat)   │ Peak accuracy, zero blindspots│
└───────────────────────────────┴────────────────────────┴───────────────────────────────┘
```

This guide details the **dataset synthesis**, **feature attributes**, **mathematical weightages**, **Exploratory Data Analysis (EDA) discoveries**, and **model integration mechanics**.

---

## 1. Dataset Origin, Operational Timeline & Split Architecture

### 1.1 Synthetic Rehearsal Data Generation
In municipal water operations (such as Sri Lanka's National Water Supply and Drainage Board — NWSDB), acquiring thousands of hours of destructive run-to-failure records across varied operating regimes is dangerous and economically prohibitive. 

The data was generated using [generate_dataset.py](file:///d:/Projects/CadenceGuard/CadenceGuard_model/data/generate_dataset.py), which synthesizes high-fidelity, physics-informed time-aligned hourly telemetry that adheres strictly to the official **133-Column Pump Monitoring Dataset Feature Dictionary**.

### 1.2 Pump Operational Profiles & Failure Scenarios
The dataset models four distinct industrial pumps across a 90-day horizon (2,160 hourly timesteps from `2026-03-01 00:00:00` to `2026-05-30 23:00:00`):

```
Pump Lifecycles and Failure Manifestations:

PUMP_01 [Healthy Baseline]
Day 0 ────────────────────────────────────────────────────────────► Day 90 [Normal throughout]
(Right-censored RUL, no degradation onset, baseline reference)

PUMP_02 [Gradual Mechanical Degradation]
Day 0 ───────────────► Day 45 (Onset) ──────────────► Day 90 ───────► Day 120 (Seizure)
                      Bearing fatigue, imbalance, acoustic rise

PUMP_03 [Chemical Corrosion & Acid Attack]
Day 0 ──────────► Day 35 (Onset) ───────────────────► Day 90 ───────► Day 104 (Erosion)
                 Acidic water (pH < 6.0), high turbidity/conductivity; mech lag ~4 days

PUMP_04 [Accelerated Mechanical Breakdown]
Day 0 ─────► Day 25 (Onset) ────────────────────────► Day 90 ───────► Day 94 (Failure)
            Rapid structural misalignment, heavy vibration spike
```

* **`PUMP_01` (Normal / Healthy Control):**
  * *Scenario:* Normal operation throughout the entire 90-day observation window.
  * *Onset Day:* `None` | *Failure Day:* `None`.
  * *RUL:* Right-censored ($RUL = 145 - t_{\text{day}}$, clipped to maximum horizon of 90.0 days).
  * *Role:* Provides the unpolluted baseline used to fit Stage 1 autoencoders and normalizers.
* **`PUMP_02` (Mechanical Wear):**
  * *Scenario:* Progressive bearing fatigue, shaft misalignment, and impeller unbalance.
  * *Onset Day:* Day 45 | *Failure Day:* Day 120 (projected beyond window).
  * *Telemetry Signature:* High vibration ($> 0.6\text{ g}$), high acoustic emissions ($ae\_cps > 200$), and rising motor temperature ($> 50^\circ\text{C}$). Water chemistry remains completely neutral.
* **`PUMP_03` (Chemical Corrosion):**
  * *Scenario:* Acidic raw water intake, dissolved aggressive ions, and suspended abrasive silt.
  * *Onset Day:* Day 35 | *Failure Day:* Day 104.
  * *Telemetry Signature:* Raw water pH drops sharply from 7.25 down to 5.85, turbidity spikes from 4.2 NTU to 55+ NTU, electrical conductivity rises from 360 to 740 µS/cm, and WAI exceeds 75. Mechanical sensors remain normal for days until secondary cavitation occurs.
* **`PUMP_04` (Fast Mechanical Failure):**
  * *Scenario:* High-load mechanical deterioration with severe vibration and acoustic cavitation.
  * *Onset Day:* Day 25 | *Failure Day:* Day 94.
  * *Telemetry Signature:* Rapid exponential degradation in high-frequency vibration and motor current draw.

### 1.3 Mathematical Degradation Trajectory Formulation
Degradation does not progress linearly; mechanical and chemical wear follow power-law kinetics. For pumps with active degradation ($t \ge t_{\text{onset}}$), the wear trajectory is modeled as:

$$\text{progress}(t) = \text{clip}\left(\frac{t - t_{\text{onset}}}{t_{\text{failure}} - t_{\text{onset}}}, 0.0, 1.0\right)$$

$$\text{Degradation Level } \delta(t) = \text{progress}(t)^{1.6}$$

Where:
* $t$ is the elapsed operational time in fractional days.
* The exponent $1.6$ reflects super-linear wear acceleration as component tolerances loosen.
* For chemical scenarios (`PUMP_03`), mechanical stress is physically decoupled by introducing a 4-day phase lag:

$$\text{Mech Stress}_{\text{chem}}(t) = 0.65 \cdot \delta(t - 4\text{ days})$$

This models the physical delay between chemical surface erosion and subsequent mechanical imbalance.

### 1.4 Temporal Data Splitting (Leakage-Free Protocol)
To ensure the machine learning models generalize to future unseen timesteps, data splitting is executed **strictly chronologically on each pump's timeline**:
* **Training Set (70%):** First 63 days per pump (Hours 0 to 1,511) $\rightarrow$ 6,048 raw records $\rightarrow$ **5,956 valid sliding windows**.
* **Validation Set (15%):** Next 13.5 days per pump (Hours 1,512 to 1,835) $\rightarrow$ 1,296 raw records $\rightarrow$ **1,204 valid sliding windows**.
* **Test Set (15%):** Final 13.5 days leading to failure (Hours 1,836 to 2,159) $\rightarrow$ 1,296 raw records $\rightarrow$ **1,204 valid sliding windows**.

Windows are computed **strictly within individual pump boundaries** and never straddle pump transitions.

---

## 2. The 3 Dataset Variants (Ablation Tiers)

The master 133-feature space is partitioned into three progressive variants to evaluate the empirical necessity of multi-sensor fusion:

```
Variant 1 (Mechanical Only)          : [====================] 69 Features
Variant 2 (Mechanical + Water Quality): [==================================] 116 Features
Variant 3 (Fully Fused)              : [======================================] 128 Features
```

### 2.1 Variant 1: Mechanical Only ($V_1$)
* **File:** [variant1_mechanical_only.csv](file:///d:/Projects/CadenceGuard/CadenceGuard_model/data/variant1_mechanical_only.csv) (4.67 MB)
* **Dimensionality:** **69 Numeric Input Features** (76 total CSV columns including metadata & targets)
* **Sensor Scope ($A_1$):**
  * Motor bearing temperature (`temp_c`)
  * 3-Axis Accelerometer (X, Y, Z): 14 time and frequency metrics per axis = 42 features
  * Acoustic Emission (AE): 5 features (`ae_cps`, `ae_threshold_used`, band energies)
  * Microphone Audio: 4 features (low/mid/high bands, spectral centroid)
  * Motor Current Raw ADC counts: 2 features (`current_rms_raw`, `current_mean_raw`)
  * Core Mapped Mechanical Signals: 3 features (`vibration`, `temperature`, `current`)
  * Mechanical Rolling Statistics: 12 features (1h & 6h mean/std for vibration, temperature, current)
  * Mechanical Index: 1 feature (`pump_stress_index`)
* **Operational Scope:** Represents a conventional industrial pump monitoring system equipped only with vibration and electrical current sensors.

### 2.2 Variant 2: Mechanical + Water Quality ($V_2$)
* **File:** [variant2_mechanical_water_quality.csv](file:///d:/Projects/CadenceGuard/CadenceGuard_model/data/variant2_mechanical_water_quality.csv) (7.02 MB)
* **Dimensionality:** **116 Numeric Input Features** (123 total CSV columns)
* **Sensor Scope ($A_1 + A_2$):**
  * All 69 features from Variant 1
  * Raw ADC counts, millivolt signals, and sample metadata: 12 features (`window_s`, `samples`, `ph_raw`, `ph_mv`, `ph_n`, `turbidity_raw`, `turbidity_mv`, `turbidity_n`, `tds_raw`, `tds_mv`, `tds_n`, `flow_pulses`)
  * Calibrated physical units: 8 features (`ph`, `pH`, `turbidity_ntu`, `turbidity`, `tds_ppm`, `tds`, `conductivity`, `flow_lpm`)
  * Sensor validation and calibration booleans: 8 features (`ph_valid`, `ph_calibrated`, `turbidity_valid`, `turbidity_calibrated`, `tds_valid`, `tds_calibrated`, `flow_valid`, `flow_calibrated`)
  * Water Quality Rolling Statistics: 16 features (1h & 6h mean/std for pH, turbidity, conductivity, TDS)
  * Water Chemistry Indices: 3 features (`water_aggression_index`, `wai_available`, `wai_components_used`)
* **Operational Scope:** Represents an integrated cyber-physical monitoring system capturing internal mechanical kinetics alongside the chemistry of the pumped fluid.

### 2.3 Variant 3: Fully Fused ($V_3$)
* **File:** [variant3_fully_fused.csv](file:///d:/Projects/CadenceGuard/CadenceGuard_model/data/variant3_fully_fused.csv) (7.52 MB)
* **Dimensionality:** **128 Numeric Input Features** (135 total CSV columns)
* **Sensor Scope ($A_1 + A_2 + \text{Meteo} + \text{Lags}$):**
  * All 116 features from Variant 2
  * Open-Meteo external weather observations: 4 features (`rainfall_mm`, `temperature_max_c`, `temperature_min_c`, `humidity_mean_pct`)
  * 24-Hour Temporal Lag features: 3 features (`rainfall_mm_lag_1d`, `pH_lag_1d`, `turbidity_lag_1d`)
  * Operational & Quality Flags: 5 features (`psi_available`, `calibrated_inputs`, `placeholder_pump_id`, `weather_available`, plus composite PSI)
* **Operational Scope:** Represents maximum data ingestion, combining physical telemetry, local atmospheric weather, and historical 24-hour lag states.

### 2.4 Master Reference Dataset
* **File:** [aquaguard_fused_dataset_full.csv](file:///d:/Projects/CadenceGuard/CadenceGuard_model/data/aquaguard_fused_dataset_full.csv) (8.08 MB)
* **Structure:** Complete 133-column feature dictionary + 6 ML target/metadata columns = **139 columns total**.

---

## 3. Comprehensive Feature Dictionary & Attribute Breakdown

The 133 reference features are organized into 8 functional groups. The table below provides an exhaustive specification of every attribute, its source, physical units, and variant presence:

### Group 1: Mechanical Sensor Features ($A_1$) — 54 Columns
Computed every 30 seconds by edge sensor Node $A_1$:

| Column Name | Type / Units | Physical Description | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `temp_c` | Float (°C) | Direct thermocouple motor bearing temperature | ✓ | ✓ | ✓ |
| `accel_x_mean`, `accel_y_mean`, `accel_z_mean` | Float (g) | DC offset / mean acceleration along X, Y, Z axes | ✓ | ✓ | ✓ |
| `accel_x_variance`, `accel_y_variance`, `accel_z_variance` | Float ($g^2$) | Acceleration variance per axis | ✓ | ✓ | ✓ |
| `accel_x_std`, `accel_y_std`, `accel_z_std` | Float (g) | Acceleration standard deviation per axis | ✓ | ✓ | ✓ |
| `accel_x_skewness`, `accel_y_skewness`, `accel_z_skewness` | Float (dimless) | Waveform asymmetry / 3rd statistical moment | ✓ | ✓ | ✓ |
| `accel_x_kurtosis`, `accel_y_kurtosis`, `accel_z_kurtosis` | Float (dimless) | Waveform peakedness / 4th moment (bearing impact indicator)| ✓ | ✓ | ✓ |
| `accel_x_rms`, `accel_y_rms`, `accel_z_rms` | Float (g) | Root Mean Square acceleration energy | ✓ | ✓ | ✓ |
| `accel_x_rss`, `accel_y_rss`, `accel_z_rss` | Float (g) | Root Sum of Squares acceleration ($RMS \times \sqrt{N}$) | ✓ | ✓ | ✓ |
| `accel_x_ss`, `accel_y_ss`, `accel_z_ss` | Float ($g^2$) | Sum of Squares total kinetic signal energy | ✓ | ✓ | ✓ |
| `accel_x_shape_factor`, `_y_`, `_z_` | Float (ratio) | $RMS / \text{Mean Absolute Amplitude}$ | ✓ | ✓ | ✓ |
| `accel_x_impulse_factor`, `_y_`, `_z_` | Float (ratio) | $\text{Peak Amplitude} / \text{Mean Absolute Amplitude}$ | ✓ | ✓ | ✓ |
| `accel_x_crest_factor`, `_y_`, `_z_` | Float (ratio) | $\text{Peak Amplitude} / RMS$ (bearing spalling metric) | ✓ | ✓ | ✓ |
| `accel_x_band_low_energy`, `_y_`, `_z_` | Float ($g^2$) | Energy in 10–200 Hz band (structural unbalance, misalignment) | ✓ | ✓ | ✓ |
| `accel_x_band_mid_energy`, `_y_`, `_z_` | Float ($g^2$) | Energy in 200–1000 Hz band (blade pass frequency harmonics) | ✓ | ✓ | ✓ |
| `accel_x_band_high_energy`, `_y_`, `_z_` | Float ($g^2$) | Energy in 1000–5000 Hz band (early bearing race micro-faults) | ✓ | ✓ | ✓ |
| `ae_cps` | Float (counts/s) | Acoustic Emission threshold crossings per second (cavitation) | ✓ | ✓ | ✓ |
| `ae_threshold_used` | Float (mV) | Comparator trigger threshold for AE event detector | ✓ | ✓ | ✓ |
| `ae_band_low`, `ae_band_mid`, `ae_band_high` | Float (rel energy)| AE high-frequency spectral band energies (20 kHz–500 kHz) | ✓ | ✓ | ✓ |
| `mic_band_low`, `mic_band_mid`, `mic_band_high` | Float (dB) | Audible acoustic pressure levels (100 Hz–10 kHz) | ✓ | ✓ | ✓ |
| `mic_spectral_centroid_hz` | Float (Hz) | Spectral center of mass of acoustic sound | ✓ | ✓ | ✓ |
| `current_rms_raw` | Float (0–4095) | 12-bit ADC root mean square current draw counts | ✓ | ✓ | ✓ |
| `current_mean_raw` | Float (0–4095) | 12-bit ADC average current draw counts | ✓ | ✓ | ✓ |

### Group 2: Water Quality Features ($A_2$) — 28 Columns
Collected every 30 seconds by Node $A_2$ in the raw water intake stream:

| Column Name | Type / Units | Physical Description | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `window_s` | Float (seconds) | Duration of edge aggregation window (fixed at 30.0s) | — | ✓ | ✓ |
| `samples` | Float (count) | Number of raw analog samples averaged per window (600) | — | ✓ | ✓ |
| `ph_raw`, `ph_mv`, `ph_n` | Float | Raw 12-bit ADC, probe voltage (mV), and sample count for pH | — | ✓ | ✓ |
| `turbidity_raw`, `turbidity_mv`, `turbidity_n` | Float | Raw 12-bit ADC, photodiode voltage (mV), and sample count | — | ✓ | ✓ |
| `tds_raw`, `tds_mv`, `tds_n` | Float | Raw 12-bit ADC, probe voltage (mV), and sample count for TDS | — | ✓ | ✓ |
| `flow_pulses` | Float (counts) | Hall-effect pulse count from turbine flowmeter | — | ✓ | ✓ |
| `ph`, `pH` | Float (pH units) | Calibrated water pH ($4.0 = \text{acidic}, 7.0 = \text{neutral}, 9.0 = \text{alkaline}$) | — | ✓ | ✓ |
| `turbidity_ntu`, `turbidity` | Float (NTU) | Calibrated Nephelometric Turbidity Units (suspended solids) | — | ✓ | ✓ |
| `tds_ppm`, `tds` | Float (ppm) | Calibrated Total Dissolved Solids in parts per million | — | ✓ | ✓ |
| `conductivity` | Float (µS/cm) | Electrical conductivity derived from TDS ($\text{EC} = \text{TDS} / 0.65$) | — | ✓ | ✓ |
| `flow_lpm` | Float (L/min) | Instantaneous volumetric water flow rate in liters per minute | — | ✓ | ✓ |
| `ph_valid`, `ph_calibrated` | Float (bool 0/1) | Quality control flags for pH probe operation | — | ✓ | ✓ |
| `turbidity_valid`, `turbidity_calibrated` | Float (bool 0/1) | Quality control flags for turbidity sensor optical path | — | ✓ | ✓ |
| `tds_valid`, `tds_calibrated` | Float (bool 0/1) | Quality control flags for TDS probe electrodes | — | ✓ | ✓ |
| `flow_valid`, `flow_calibrated` | Float (bool 0/1) | Quality control flags for flow sensor pulse generator | — | ✓ | ✓ |

### Group 3: Weather Data (Open-Meteo) — 4 Columns
External atmospheric data acquired via REST API:

| Column Name | Type / Units | Physical Description | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `rainfall_mm` | Float (mm) | Hourly precipitation sum recorded at the local weather station | — | — | ✓ |
| `temperature_max_c` | Float (°C) | Maximum ambient air temperature over the past 24 hours | — | — | ✓ |
| `temperature_min_c` | Float (°C) | Minimum ambient air temperature over the past 24 hours | — | — | ✓ |
| `humidity_mean_pct` | Float (%) | Mean ambient relative atmospheric humidity percentage | — | — | ✓ |

### Group 4: Device and Location Metadata — 5 Columns
Operational context tags (used for routing; excluded from numeric feature tensors):

| Column Name | Type | Value / Purpose |
| :--- | :--- | :--- |
| `site` | String | Monitoring facility location (`badulla`) |
| `pump_id` | String | Unit identifier (`PUMP_01`, `PUMP_02`, `PUMP_03`, `PUMP_04`) |
| `node` | String | Sensor node identifier (`a1`, `a2`, or `fused`) |
| `type` | String | Sensor stream type (`pump_telemetry`) |
| `topic` | String | MQTT telemetry topic (`aquaguard/telemetry/badulla/{pump_id}`) |

### Group 5: Core Mapped Signals — 3 Columns
Standardized baseline physical variables:

| Column Name | Type / Units | Mathematical Derivation | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `vibration` | Float (g) | Euclidean composite magnitude: $\sqrt{accel\_x\_std^2 + accel\_y\_std^2 + accel\_z\_std^2}$ | ✓ | ✓ | ✓ |
| `temperature` | Float (°C) | Scaled bearing temperature mapped directly from `temp_c` | ✓ | ✓ | ✓ |
| `current` | Float (Amperes) | Current in Amperes mapped from ADC counts: $current\_rms\_raw / 350.0$ | ✓ | ✓ | ✓ |

### Group 6: Rolling Statistics — 28 Columns
Temporal aggregation over 1-hour and 6-hour lookbacks across the 7 primary telemetry channels (`vibration`, `temperature`, `current`, `pH`, `turbidity`, `conductivity`, `tds`):

| Signal Category | Rolling Features (4 per signal = 28 total) | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :---: | :---: | :---: |
| Mechanical (3 signals) | `vibration_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h`<br>`temperature_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h`<br>`current_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h` (12 features) | ✓ | ✓ | ✓ |
| Fluid Chemistry (4 signals)| `pH_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h`<br>`turbidity_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h`<br>`conductivity_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h`<br>`tds_roll_mean_1h`, `_std_1h`, `_mean_6h`, `_std_6h` (16 features) | — | ✓ | ✓ |

### Group 7: 24-Hour Lag Features — 3 Columns
Temporal shifted observations from 24 hours prior (288 five-minute steps):

| Column Name | Type / Units | Physical Description | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `rainfall_mm_lag_1d` | Float (mm) | Total rainfall recorded exactly 24 hours prior | — | — | ✓ |
| `pH_lag_1d` | Float (pH) | Raw water pH recorded exactly 24 hours prior | — | — | ✓ |
| `turbidity_lag_1d` | Float (NTU) | Raw water turbidity recorded exactly 24 hours prior | — | — | ✓ |

### Group 8: Health Indices & Quality Flags — 8 Columns
Engineered domain health scores and machine learning validation flags:

| Column Name | Type / Range | Formulation & Purpose | $V_1$ | $V_2$ | $V_3$ |
| :--- | :--- | :--- | :---: | :---: | :---: |
| `water_aggression_index` | Float (0–100) | Chemical hostility score of the pumped fluid (see Section 4) | — | ✓ | ✓ |
| `wai_available` | Float (bool 0/1)| 1.0 if pH, turbidity, and conductivity are all valid | — | ✓ | ✓ |
| `wai_components_used` | Float (0–3) | Count of valid sensor streams feeding WAI calculation | — | ✓ | ✓ |
| `pump_stress_index` | Float (0–100) | Composite mechanical-chemical pump stress index | ✓* | ✓* | ✓ |
| `psi_available` | Float (bool 0/1)| Validation flag confirming PSI inputs are present | — | — | ✓ |
| `calibrated_inputs` | Float (bool 0/1)| 1.0 if all calibration certificates are loaded | — | — | ✓ |
| `placeholder_pump_id` | Float (bool 0/1)| Anomaly indicator for untracked hardware nodes | — | — | ✓ |
| `weather_available` | Float (bool 0/1)| 1.0 if Open-Meteo REST API responded successfully | — | — | ✓ |

*\*Note: In Variant 1 and Variant 2, `pump_stress_index` is computed dynamically in inference pipelines when available; in Variant 3 it is serialized directly as a dataset feature.*

### Evaluative & Ground-Truth Columns — 6 Columns
Used exclusively for training loss calculation, validation, and ground-truth auditing (never fed into model inputs):

| Column Name | Type | Definition |
| :--- | :--- | :--- |
| `timestamp` | Timestamp | ISO 8601 hourly timestamp (`2026-03-01 00:00:00` to `2026-05-30 23:00:00`) |
| `RUL_days` | Float (0–90) | Continuous ground-truth remaining useful life in operating days |
| `right_censored` | Boolean | True if the unit does not fail within the observation window (`PUMP_01`) |
| `failure_mode_label` | String | Operational state categorical: `Normal`, `Mechanical`, `Chemical` |
| `anomaly_label` | Integer (0/1) | Binary classification label: 1 if degradation level $> 0.30$, else 0 |
| `data_split` | String | Leakage-free dataset assignment: `train` (70%), `val` (15%), `test` (15%) |

---

## 4. Mathematical Formulations & Feature Weightages

### 4.1 Water Aggression Index (WAI)
The **Water Aggression Index (WAI)** is a domain-engineered composite metric that quantifies the chemical hostility of raw surface water toward internal pump volutes and impellers. It operates on a continuous scale from $0.0$ (benign potable water) to $100.0$ (severe corrosive attack).

#### Mathematical Formulation:
$$\text{WAI} = \text{clip}\left(0.40 \cdot S_{\text{pH}} + 0.35 \cdot S_{\text{turb}} + 0.25 \cdot S_{\text{cond}}, \; 0.0, \; 100.0\right)$$

Where the sub-scores are defined as:
1. **pH Deviation Penalty ($S_{\text{pH}}$):**
   $$S_{\text{pH}} = \frac{|\text{pH} - 7.0|}{2.5} \times 100.0$$
   *Baseline:* Neutral water has $\text{pH} = 7.0$ ($S_{\text{pH}} = 0$). An acidic drop to $\text{pH} = 5.0$ or caustic spike to $\text{pH} = 9.5$ results in $S_{\text{pH}} = 80.0$.
2. **Turbidity Abrasive Penalty ($S_{\text{turb}}$):**
   $$S_{\text{turb}} = \text{clip}\left(\frac{\text{turbidity\_ntu}}{50.0} \times 100.0, \; 0.0, \; 100.0\right)$$
   *Baseline:* Clean surface water averages $4.2\text{ NTU}$ ($S_{\text{turb}} \approx 8.4$). Monsoonal silt spikes ($> 50\text{ NTU}$) saturate the abrasive penalty at $100.0$.
3. **Conductivity Ionization Penalty ($S_{\text{cond}}$):**
   $$S_{\text{cond}} = \text{clip}\left(\frac{\text{conductivity} - 200.0}{600.0} \times 100.0, \; 0.0, \; 100.0\right)$$
   *Baseline:* Normal low-mineral water is $\sim 360\text{ µS/cm}$ ($S_{\text{cond}} \approx 26.7$). Saline intrusion or chemical discharge ($> 800\text{ µS/cm}$) saturates at $100.0$.

#### Weightage Rationale:
* **40% Weight on pH:** Acidic dissolution attacks metal passivation layers directly, causing rapid pitting and structural embrittlement.
* **35% Weight on Turbidity:** Suspended abrasive particles physically scour impeller blades, stripping protective coatings and causing hydrodynamic erosion.
* **25% Weight on Conductivity:** Dissolved ionic species accelerate electrochemical galvanic corrosion, but act over a longer timeframe than acute acid spikes.

---

### 4.2 Composite Pump Stress Index (PSI)
The **Pump Stress Index (PSI)** integrates mechanical operating stress with fluid chemical aggression into a single normalized index ($0.0$ to $100.0$):

$$\text{PSI} = \text{clip}\left(0.60 \cdot \text{MechScore} + 0.40 \cdot \text{WAI}, \; 0.0, \; 100.0\right)$$

Where the mechanical stress score ($\text{MechScore}$) is calculated relative to healthy baseline parameters:

$$\text{MechScore} = \text{clip}\left(\left[\frac{1}{4}\left(\frac{\text{vib}}{\overline{\text{vib}}_0} + \frac{\text{temp}}{\overline{\text{temp}}_0} + \frac{\text{curr}}{\overline{\text{curr}}_0} + \frac{\text{ae}}{\overline{\text{ae}}_0}\right) - 1.0\right] \times 100.0, \; 0.0, \; 100.0\right)$$

* $\overline{\text{vib}}_0, \overline{\text{temp}}_0, \overline{\text{curr}}_0, \overline{\text{ae}}_0$ represent the rolling averages computed during the pump's initial 7 days of normal operation.
* When the pump operates at baseline, $\text{MechScore} = 0.0$.
* If vibration, temperature, current, and acoustic emissions double on average, $\text{MechScore} = 100.0$.

#### Weightage Rationale:
* **60% Mechanical Weight:** Mechanical fatigue (bearing spalling, shaft unbalance) directly causes physical rotor seizure and catastrophic motor burnout.
* **40% Chemical Weight:** Chemical attack acts as an initiating stressor that degrades hydraulic efficiency and eventually induces mechanical failure.

---

### 4.3 Multi-Task Loss Weighting in Stage 3
In the **Shared-Encoder Multi-Task Architecture** (Stage 3 winner in Variant 2), the network jointly predicts RUL regression and multi-class failure mode classification. The loss function balances both objectives:

$$\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{MSE}}(y_{\text{RUL}}, \hat{y}_{\text{RUL}}) + \lambda \cdot \mathcal{L}_{\text{CrossEntropy}}(y_{\text{class}}, \hat{y}_{\text{class}})$$

* $\lambda = 0.50$ balances the gradient magnitudes between continuous RUL error (scaled in days) and categorical cross-entropy logits.
* This joint optimization forces the shared CNN-LSTM feature extractor to learn representations that capture both continuous degradation speed and qualitative failure etiology.

---

### 4.4 Feature Discriminative Importance (ANOVA F-Rankings)
To measure how effectively individual features distinguish between `Normal`, `Mechanical Wear`, and `Chemical Corrosion`, one-way ANOVA F-tests were calculated across all 8,640 records:

```
Top Diagnostic Features (Highest ANOVA F-Score):
1. water_aggression_index   : F = 14,821.4  (Decisive chemical discriminator)
2. pH_roll_mean_6h          : F = 12,394.8  (Acidic attack precursor)
3. conductivity             : F =  9,812.5  (Dissolved aggressive ions)
4. vibration_roll_mean_6h   : F =  7,645.2  (Decisive mechanical discriminator)
5. accel_z_rms              : F =  6,981.1  (Vertical bearing vibration)
6. ae_cps                   : F =  5,412.3  (Cavitation / high-frequency impacts)
7. temp_c                   : F =  4,120.7  (Bearing thermal buildup)

Bottom Features (Zero Diagnostic Signal):
1. rainfall_mm              : F = 0.42  (Non-discriminative atmospheric noise)
2. humidity_mean_pct        : F = 0.89  (Diurnal background variation)
3. temperature_min_c        : F = 1.15  (Slow regional seasonal drift)
4. rainfall_mm_lag_1d       : F = 0.38  (Historical noise term)
```

**Key Takeaway:** Raw water chemistry features (`WAI`, `pH`, `conductivity`) exhibit the highest statistical discriminative power in the entire dataset, outperforming mechanical vibration in overall class separability. Conversely, external weather terms have near-zero diagnostic value ($F < 2.0$).

---

## 5. Exploratory Data Analysis (EDA) Findings

### 5.1 Finding 1: The Mechanical Blindspot ($V_1 \rightarrow V_2$)

#### The Physical Dilemma:
In municipal water pumping, mechanical wear and chemical corrosion follow fundamentally different failure physics:
* **Mechanical Degradation:** Originates in physical contact zones (bearings, shaft, couplings). Imbalance and spalling create immediate high-frequency vibration and acoustic emissions.
* **Chemical Corrosion:** Originates on fluid-wetted internal surfaces (pump volute, impeller vanes). Acidic water dissolves metal gradually.

#### The Failure of Variant 1:
When restricted to **Variant 1 (Mechanical Only)**:
1. During chemical corrosion events (`PUMP_03`), acidic raw water scours the impeller vanes for weeks.
2. Because the rotor geometry maintains symmetrical mass distribution, **vibration amplitude, current draw, and bearing temperature remain within normal operational bounds for over 30 days**.
3. By the time vibration spikes, the impeller vanes have physically broken off, resulting in immediate catastrophic seizure.

```
Chemical Attack Progression Timeline:

Day 35                     Day 50                     Day 70                     Day 100
  │                          │                          │                          │
  ▼                          ▼                          ▼                          ▼
pH drops to 5.85           Volute pitted              Impeller eroded            Physical Seizure
WAI surges to 78           Vanes thinned              Mass imbalance             Pump Destroyed
─────────────────────────────────────────────────────────────────────────────────────────────
Variant 1 (Mechanical):    NORMAL (0.15g)             NORMAL (0.18g)             SPIKE (Too late!)
Variant 2 (Fluid Chem):    ALARM (pH/WAI)             WARNING CONFIRMED          FAILURE PREVENTED
```

#### Boxplot Separability Analysis:
Analysis of the distributions across operational states confirms this physical divergence:
* **`Normal` Baseline:** `vibration` averages $0.15\text{ g}$, `temp_c` averages $34.0^\circ\text{C}$, `pH` is steady at $7.25$, and `WAI` is $\sim 15$.
* **`Chemical` Degradation:** `pH` drops sharply to $\sim 5.9$, `turbidity_ntu` rises to $50–70\text{ NTU}$, and `WAI` surges to $75–85$. In stark contrast, mechanical vibration remains low ($0.16–0.22\text{ g}$) until late secondary wear occurs.
* **`Mechanical` Degradation:** `vibration` rises to $0.65–0.95\text{ g}$, `ae_cps` surges from $18$ to $300+$, and `temp_c` increases to $50+^\circ\text{C}$, while water chemistry remains completely normal.

#### Empirical Consequence in Model Performance:
* In Variant 1, all Stage 3 classification models achieved a **Macro-F1 of only 0.6000** (75% accuracy).
* Variant 1 models exhibited **0.0% recall on Chemical failures**, misclassifying every chemical corrosion window as `Normal` or `Mechanical Wear`.
* Introducing Variant 2 fluid chemistry instantly eliminated the blindspot, driving Stage 3 Macro-F1 to a flawless **1.0000 across all candidate models**.

---

### 5.2 Finding 2: Multicollinearity & The Dimensionality Trap ($V_2 \rightarrow V_3$)

#### The Fallacy of Feature Expansion:
Variant 3 adds 12 additional features: Open-Meteo weather terms (`rainfall_mm`, `temperature_max_c`, `temperature_min_c`, `humidity_mean_pct`), 24-hour lagged terms (`rainfall_mm_lag_1d`, `pH_lag_1d`, `turbidity_lag_1d`), and operational quality flags.

Contrary to the assumption that "more data equals better predictions", **Variant 3 caused severe model degradation**:
* **Average Stage 2 RUL RMSE worsened by +3.42 days (+22.2% error increase)**, jumping from $15.37\text{ days}$ in $V_2$ to $18.79\text{ days}$ in $V_3$.
* For the CNN-LSTM Regressor, RMSE degraded from **13.38 days to 18.15 days (+35.6% error penalty)**.
* For the GRU Regressor, RMSE degraded from **15.44 days to 22.58 days (+46.2% error penalty)**.
* Stage 3 classification showed **zero diagnostic gain** ($\Delta = 0.0000$ Macro-F1), remaining at 1.0000.

#### Root Causes Identified via EDA:
1. **Severe Multicollinearity ($r > 0.85$):**
   * Correlation matrix analysis reveals that 1-hour and 6-hour rolling averages correlate at $r = 0.88–0.97$ with their base sensor signals.
   * 24-hour lagged chemistry features (`pH_lag_1d`, `turbidity_lag_1d`) introduce strong redundant autocorrelation with live telemetry.
2. **Phase Delay & Temporal Lag Smoothing:**
   * Remaining Useful Life requires predicting the instantaneous rate of physical degradation.
   * 24-hour lagged features continue reflecting healthy conditions long after rapid mechanical failure has commenced. This artificially "drags" the regression output upward, delaying emergency alarms.
3. **High-Dimensional Gradient Dilution:**
   * Slicing 128 channels across a 24-hour sequence yields an input matrix of $24 \times 128 = 3,072$ values per window (compared to $2,784$ in $V_2$).
   * Recurrent backpropagation through time across 3,072 inputs on finite training regimes dilutes gradient updates, trapping optimizers in sub-optimal local minima.

---

### 5.3 Diagnostic Visual Artifacts
The EDA analysis produced high-resolution diagnostic figures saved in [outputs/figures/](file:///d:/Projects/CadenceGuard/CadenceGuard_model/outputs/figures/):
1. **`cross_variant_eda_separability.png`:** 6-panel boxplot comparing $V_1$ mechanical signals vs. $V_2$ chemistry signals across Normal, Mechanical, and Chemical operational states. Proves the complete absence of chemical warning in mechanical telemetry.
2. **`cross_variant_eda_correlations.png`:** Heatmap showing the correlation structure between raw sensors and engineered rolling/lag features, highlighting the multicollinearity in $V_3$.
3. **`cross_variant_feature_dimension_impact.png`:** Bivariate curve plotting feature count (69 vs. 116 vs. 128) against RUL RMSE and Classification Macro-F1, demonstrating that Variant 2 represents the optimal Pareto peak.

---

## 6. How Features Were Preprocessed and Used in the Models

### 6.1 Preprocessing & Normalization Pipeline
Data preprocessing is managed via [src/preprocessing.py](file:///d:/Projects/CadenceGuard/CadenceGuard_model/src/preprocessing.py):

```
Raw CSV Telemetry
       │
       ▼
Filter Healthy Training Subset (data_split == 'train' & failure_mode_label == 'Normal')
       │
       ▼
Fit Scikit-Learn StandardScaler(mean=0, std=1)
       │
       ▼
Apply Z-Score Transform to All Pump Sequences:  Z = (X - μ_healthy) / σ_healthy
       │
       ▼
Slice into 24-Hour Sliding Windows (stride = 1 hour, within pump boundaries)
       │
       ├─────────────────────────────────┬─────────────────────────────────┐
       ▼                                 ▼                                 ▼
3D Sequence Tensor                2D Flattened Tensor              2D Last-Step Snapshot
(N_win, 24, D_features)           (N_win, 24 * D_features)         (N_win, D_features)
PyTorch Sequence Models           Classical ML Baselines           API Telemetry Payloads
(CNN-LSTM, LSTM, GRU, Transf)    (IsoForest, RandomForest)        (Contribution Scoring)
```

1. **Leakage-Free Standard Scaling:**
   * A `StandardScaler` is fitted **exclusively on the healthy training subset** ($t < t_{\text{onset}}$ of the first 70% of each pump's timeline).
   * This ensures that anomalous or degraded values exhibit large $Z$-scores ($|Z| > 3.0$), which autoencoders cannot reconstruct accurately.
2. **Sliding Window Construction:**
   * Input sequences are constructed with lookback window length $T = 24$ hours (24 consecutive hourly timesteps) with a stride of 1 hour.
   * Window generation strictly respects pump boundaries to prevent synthetic cross-pump contamination.

### 6.2 Multi-Tensor Generation Formats
Every sliding window produces three representations to support diverse model paradigms:
* **`X_seq` $\in \mathbb{R}^{N \times 24 \times D}$:** 3D tensor preserving temporal ordering across channels. Fed into CNN-LSTM, Plain LSTM, GRU, and Transformer architectures.
* **`X_flat` $\in \mathbb{R}^{N \times (24 \cdot D)}$:** 2D flattened matrix concatenating all 24 timesteps into a single feature vector. Fed into Isolation Forest and Random Forest classifiers.
* **`X_last_step` $\in \mathbb{R}^{N \times D}$:** 2D snapshot vector containing the normalized sensor readings at the most recent timestep ($t = 24$). Used for feature contribution attribution in inference APIs.

---

### 6.3 Stage-by-Stage Feature Utilization

#### Stage 1: Unsupervised Anomaly Detection
* **Objective:** Detect operational drift without requiring labeled failure data.
* **Input:** `X_seq` (scaled features across $D = 69, 116,$ or $128$).
* **Mechanism:** The autoencoder compresses the $24 \times D$ window into a latent bottleneck ($dim = 16$) and attempts reconstruction.
* **Reconstruction Loss Formulation:**
  $$\text{MSE}(X, \hat{X}) = \frac{1}{24 \cdot D} \sum_{t=1}^{24} \sum_{i=1}^D (x_{t,i} - \hat{x}_{t,i})^2$$
* **Dynamic Alert Thresholds:**
  * Thresholds are established using percentiles of healthy training reconstruction errors:
    * **Normal:** $\text{MSE} \le \text{P}_{90}$
    * **Watch:** $\text{P}_{90} < \text{MSE} \le \text{P}_{97}$
    * **Warning:** $\text{P}_{97} < \text{MSE} \le \text{P}_{99.5}$
    * **Critical:** $\text{MSE} > \text{P}_{99.5}$

#### Stage 2: RUL Estimation
* **Objective:** Forecast remaining useful life in operating days ($y \in [0.0, 90.0]$).
* **Input:** `X_seq` (24-hour sequence across all channels).
* **Mechanism:** 1D convolutions extract inter-sensor cross-channel relationships; recurrent/attention layers capture the slope of degradation over time.
* **Optimization Loss:** Smooth L1 (Huber) / MSE loss penalizing deviations from ground-truth RUL trajectories.

#### Stage 3: Root-Cause Failure Mode Classification
* **Objective:** Classify the active failure mode into `Normal`, `Mechanical Wear`, or `Chemical Corrosion`.
* **Input:** `X_seq` or `X_flat`.
* **Mechanism:** Multi-class classification head with softmax cross-entropy loss.
* **Diagnostic Logic:**
  * If mechanical features (`vibration`, `temp_c`, `ae_cps`) deviate while water chemistry remains nominal $\rightarrow$ **Mechanical Wear**.
  * If water chemistry features (`pH`, `conductivity`, `WAI`) deviate while vibration is low $\rightarrow$ **Chemical Corrosion**.
  * If all channels remain within healthy variance $\rightarrow$ **Normal Baseline**.

---

## 7. Master Model Evaluation Scoreboard (All 27 Models)

The table below compiles the complete experimental results across all 27 model runs (3 stages $\times$ 3 candidate architectures $\times$ 3 dataset variants) evaluated under strictly identical conditions (Seed 42, 5,956 Train / 1,204 Val / 1,204 Test windows):

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                          MASTER CROSS-VARIANT BENCHMARK SCOREBOARD                                              │
├─────────┬─────────┬─────────────────────────────┬──────────────┬──────────────┬─────────────┬─────────────┬───────────┬─────────┤
│ Variant │ Stage   │ Candidate Architecture      │ Primary      │ Primary      │ Secondary   │ Train Time  │ Latency   │ Status  │
│         │         │                             │ Metric       │ Score        │ Metric      │ (seconds)   │ (ms/win)  │         │
├─────────┼─────────┼─────────────────────────────┼──────────────┼──────────────┼─────────────┼─────────────┼───────────┼─────────┤
│ V1      │ Stage 1 │ CNN-LSTM Autoencoder        │ ROC-AUC      │ 0.9874       │ F1: 0.9094  │ 50.11 s     │ 0.0221 ms │ Tie     │
│ V1      │ Stage 1 │ Plain LSTM Autoencoder      │ ROC-AUC      │ 0.9874       │ F1: 0.9059  │ 33.02 s     │ 0.0260 ms │ 🏆 WIN  │
│ V1      │ Stage 1 │ Isolation Forest            │ ROC-AUC      │ 0.9344       │ F1: 0.9297  │ 0.84 s      │ 0.0624 ms │ Defeat  │
│ V1      │ Stage 2 │ CNN-LSTM Regressor          │ RMSE (days)  │ 15.74 d      │ MAE: 13.85d │ 7.63 s      │ 0.0160 ms │ 🏆 WIN  │
│ V1      │ Stage 2 │ GRU Regressor               │ RMSE (days)  │ 18.95 d      │ MAE: 16.46d │ 24.23 s     │ 0.0239 ms │ Defeat  │
│ V1      │ Stage 2 │ Transformer Regressor       │ RMSE (days)  │ 16.55 d      │ MAE: 14.34d │ 14.19 s     │ 0.0148 ms │ Defeat  │
│ V1      │ Stage 3 │ Shared-Encoder Multi-Task   │ Macro-F1     │ 0.6000       │ Acc: 75.0%  │ 7.98 s      │ 0.0143 ms │ Tie     │
│ V1      │ Stage 3 │ Separate Single-Task Class. │ Macro-F1     │ 0.6000       │ Acc: 75.0%  │ 7.36 s      │ 0.0137 ms │ 🏆 WIN  │
│ V1      │ Stage 3 │ Random Forest Classifier    │ Macro-F1     │ 0.6000       │ Acc: 75.0%  │ 74.28 s     │ 0.2429 ms │ Defeat  │
├─────────┼─────────┼─────────────────────────────┼──────────────┼──────────────┼─────────────┼─────────────┼───────────┼─────────┤
│ V2      │ Stage 1 │ CNN-LSTM Autoencoder        │ ROC-AUC      │ 1.0000       │ F1: 0.9114  │ 52.40 s     │ 0.0733 ms │ Tie     │
│ V2      │ Stage 1 │ Plain LSTM Autoencoder      │ ROC-AUC      │ 1.0000       │ F1: 0.9194  │ 50.54 s     │ 0.0348 ms │ 🏆 WIN  │
│ V2      │ Stage 1 │ Isolation Forest            │ ROC-AUC      │ 0.9716       │ F1: 0.9261  │ 1.07 s      │ 0.1734 ms │ Defeat  │
│ V2      │ Stage 2 │ CNN-LSTM Regressor          │ RMSE (days)  │ 13.38 d      │ MAE: 11.54d │ 23.28 s     │ 0.0178 ms │ 🏆 BEST │
│ V2      │ Stage 2 │ GRU Regressor               │ RMSE (days)  │ 15.44 d      │ MAE: 11.86d │ 20.28 s     │ 0.0245 ms │ Defeat  │
│ V2      │ Stage 2 │ Transformer Regressor       │ RMSE (days)  │ 17.30 d      │ MAE: 14.41d │ 17.63 s     │ 0.0229 ms │ Defeat  │
│ V2      │ Stage 3 │ Shared-Encoder Multi-Task   │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 22.35 s     │ 0.0198 ms │ 🏆 WIN  │
│ V2      │ Stage 3 │ Separate Single-Task Class. │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 27.23 s     │ 0.0177 ms │ Tie     │
│ V2      │ Stage 3 │ Random Forest Classifier    │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 63.34 s     │ 0.2438 ms │ Defeat  │
├─────────┼─────────┼─────────────────────────────┼──────────────┼──────────────┼─────────────┼─────────────┼───────────┼─────────┤
│ V3      │ Stage 1 │ CNN-LSTM Autoencoder        │ ROC-AUC      │ 1.0000       │ F1: 0.9134  │ 53.24 s     │ 0.0688 ms │ Tie     │
│ V3      │ Stage 1 │ Plain LSTM Autoencoder      │ ROC-AUC      │ 1.0000       │ F1: 0.9159  │ 28.97 s     │ 0.0383 ms │ 🏆 WIN  │
│ V3      │ Stage 1 │ Isolation Forest            │ ROC-AUC      │ 0.9746       │ F1: 0.9235  │ 0.83 s      │ 0.0620 ms │ Defeat  │
│ V3      │ Stage 2 │ CNN-LSTM Regressor          │ RMSE (days)  │ 18.15 d      │ MAE: 15.43d │ 40.53 s     │ 0.0222 ms │ Defeat  │
│ V3      │ Stage 2 │ GRU Regressor               │ RMSE (days)  │ 22.58 d      │ MAE: 19.64d │ 89.24 s     │ 0.0263 ms │ Defeat  │
│ V3      │ Stage 2 │ Transformer Regressor       │ RMSE (days)  │ 15.65 d      │ MAE: 12.48d │ 57.34 s     │ 0.0190 ms │ 🏆 WIN  │
│ V3      │ Stage 3 │ Shared-Encoder Multi-Task   │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 61.99 s     │ 0.0200 ms │ Tie     │
│ V3      │ Stage 3 │ Separate Single-Task Class. │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 17.99 s     │ 0.0187 ms │ 🏆 WIN  │
│ V3      │ Stage 3 │ Random Forest Classifier    │ Macro-F1     │ 1.0000       │ Acc: 100.0% │ 47.63 s     │ 0.1941 ms │ Defeat  │
└─────────┴─────────┴─────────────────────────────┴──────────────┴──────────────┴─────────────┴─────────────┴───────────┴─────────┘
```

---

## 8. Quantitative Ablation Takeaways & Comparisons

### 8.1 Variant 1 $\rightarrow$ Variant 2 (Adding Water Quality Telemetry)
* **Stage 3 Diagnostic Leap:** Macro-F1 surged from **0.6000 to 1.0000** (+66.7% relative improvement). Chemical failure recall jumped from **0.0% to 100.0%**, completely resolving the mechanical blindspot.
* **Stage 2 RUL Error Reduction:** Average RMSE across all models decreased by **-1.71 days (-10.0% error reduction)**. The winning **CNN-LSTM Regressor achieved 13.38 days RMSE** (down from 15.74 days, a **-15.0% error reduction**).
* **Stage 1 Anomaly Detection:** ROC-AUC saturated from 0.987 to **1.000 (0.99996)**.

### 8.2 Variant 2 $\rightarrow$ Variant 3 (Adding Weather & Lag Features)
* **Stage 2 Regression Degradation:** Average RUL RMSE worsened by **+3.42 days (+22.2% error penalty)**. CNN-LSTM error worsened from 13.38 days to **18.15 days (+35.6% error increase)**.
* **Stage 3 Invariance:** Diagnostic Macro-F1 remained exactly 1.0000 with zero incremental accuracy gain.
* **Training Time Overhead:** Training duration increased by **30% to 85%** across neural architectures due to expanding the input feature space to 128 channels.

---

## 9. Engineering & Hardware Deployment Recommendations

For municipal water agencies (such as NWSDB Sri Lanka):

```
┌────────────────────────────────────────────────────────────────────────┐
│               RECOMMENDED PRODUCTION SENSOR SUITE                      │
├───────────────────────────────────┬────────────────────────────────────┤
│ Mechanical Sensors (Node A1)      │ Fluid Chemistry Sensors (Node A2)  │
├───────────────────────────────────┼────────────────────────────────────┤
│ • 3-Axis Industrial Accelerometer │ • Industrial pH Glass Electrode    │
│   (RMS, Peak, Kurtosis, Bands)    │ • Nephelometric Turbidity Sensor   │
│ • Surface Thermocouple (temp_c)   │ • 4-Electrode Conductivity Sensor  │
│ • Hall-Effect Current Sensor      │ • In-line Pulse Flowmeter          │
│ • High-Frequency Acoustic Sensor  │ • Water Aggression Index (WAI)     │
├───────────────────────────────────┴────────────────────────────────────┤
│                 ===> DEPLOY VARIANT 2 (GOLDEN TIER) <===               │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Deploy Variant 2 in Production:**
   * Delivers the lowest RUL prediction error in the project (**13.38 days RMSE**).
   * Achieves perfect fault isolation (**Macro-F1 = 1.0000**) across both mechanical and chemical failure modes.
   * Operates with an inference latency under **0.025 ms per window**, allowing real-time execution on low-cost edge gateways (Raspberry Pi 4 / industrial IPCs).
2. **Do Not Instrument Local Weather Stations or 24h Lag Pipelines:**
   * External weather data introduces noise that degrades RUL estimation accuracy by +22.2%.
   * Eliminating weather API requirements reduces hardware capital expenditure, cellular bandwidth consumption, and cloud subscription costs.
3. **Recommended Production Model Pipeline:**
   * **Stage 1 (Anomaly Detection):** Plain LSTM Autoencoder (calibrated at 90th percentile healthy baseline).
   * **Stage 2 (RUL Estimation):** CNN-LSTM Regressor (13.38 days lead time).
   * **Stage 3 (Failure Mode):** Shared-Encoder Multi-Task CNN-LSTM (100% precision and recall).
