// Content for the four research components, taken from the project proposal (same text as the website).
export interface ResearchComponent {
  id: string
  code: string
  short: string
  title: string
  owner: string
  ownerId: string
  tagline: string
  question: string
  context: string
  signalsLabel: string
  signals: [string, string][]
  stepsLabel: string
  steps: [string, string, string][]
  adds: [string, string][]
  metric: [string, string]
}

export const COMPONENTS: ResearchComponent[] = [
  {
    id: 'a1',
    code: 'A1',
    short: 'Mechanical',
    title: 'Mechanical IoT Sensor Layer & Edge Intelligence',
    owner: 'Dissanayake H.K',
    ownerId: 'IT23289116',
    tagline: 'Listens to the pump’s body — and decides on-device what is worth sending.',
    question:
      'Does processing sensor data on the device itself — instead of sending raw data to a server — meaningfully reduce bandwidth and response time without sacrificing accuracy?',
    context:
      'NWSDB pump rooms often have no WiFi, only weak mobile signal — so continuously streaming raw sensor data isn’t realistic.',
    signalsLabel: 'Four sensors, one location',
    signals: [
      ['Accelerometer', 'Vibration'],
      ['Acoustic', 'High-frequency wear signatures'],
      ['Current', 'Motor electrical signature'],
      ['Temperature', 'Bearing / motor heat'],
    ],
    stepsLabel: 'How A1 decides when to act',
    steps: [
      ['Tier 0', 'Always-on cheap check', 'Constant lightweight monitoring — a quick, low-cost calculation, not full analysis.'],
      ['Tier 1', 'Triggered deeper check', 'Detailed frequency analysis, compared against a model trained only on healthy baseline data.'],
      ['Tier 2', 'Sends alert, not raw data', 'A compact alert goes over the network — never the raw waveform.'],
    ],
    adds: [
      ['A tradeoff no one has quantified', 'Measures the real bandwidth / accuracy tradeoff of edge processing on affordable, low-power hardware.'],
      ['Saves power by design', 'Expensive analysis only runs when something actually looks off.'],
      ['Names the failing part', 'Bearing fault frequencies (BPFO / BPFI / BSF / FTF) and MCSA point to which part is wearing.'],
    ],
    metric: ['~85%', 'real-world accuracy target'],
  },
  {
    id: 'a2',
    code: 'A2',
    short: 'Water quality',
    title: 'Water Quality Sensing & Edge Intelligence',
    owner: 'Perera H J A M',
    ownerId: 'IT23309074',
    tagline: 'Reads the water before it reads the metal.',
    question: 'Can changes in water quality provide an early warning of pump degradation?',
    context:
      'Timestamps are kept throughout, so A2 produces a time series, not isolated readings — each parameter gives a different view of the water.',
    signalsLabel: 'Four channels, one ESP32-S3',
    signals: [
      ['pH', 'Chemical condition'],
      ['Turbidity', 'Suspended particles'],
      ['Conductivity / TDS', 'Dissolved-ion condition'],
      ['Flow rate', 'Hydraulic condition'],
    ],
    stepsLabel: 'How A2 turns water data into intelligence',
    steps: [
      ['Step 1', 'Sense & validate', 'Calibrated, validated readings — a reliability step.'],
      ['Step 2', 'Learn normal', 'A healthy water-condition baseline from operating data.'],
      ['Step 3', 'Detect / forecast', 'Unsupervised anomaly detection plus short-horizon forecasting.'],
      ['Step 4', 'Early-warning context', 'An event with anomaly score, severity, confidence and timing.'],
    ],
    adds: [
      ['Water quality as predictive context', 'Not a standalone monitoring problem — context for pump maintenance.'],
      ['Detection plus forecasting', 'Edge anomaly detection combined with short-horizon forecasts of key variables.'],
      ['Tests the leading indicator', 'Do water-quality events precede mechanical degradation — and by how much?'],
    ],
    metric: ['t₁ − t₀', 'the lead time under investigation'],
  },
  {
    id: 'b',
    code: 'B',
    short: 'Fusion',
    title: 'Data Fusion & Feature Engineering Pipeline',
    owner: 'Masimbula M V P P',
    ownerId: 'IT23188204',
    tagline: 'It doesn’t sense, and it doesn’t predict. It prepares the evidence.',
    question:
      'Does fusing mechanical, water-quality, and rainfall data through engineered features detect pump degradation earlier and more reliably than any single data source alone?',
    context:
      'Validated on synthetic mechanical / water data plus one real dataset — historical rainfall for Badulla from Open-Meteo.',
    signalsLabel: 'Engineered features out',
    signals: [
      ['Rolling statistics', 'Short-window mean / trend per sensor'],
      ['Lag features', 'Recent past readings, so trends show'],
      ['WAI', 'Water Aggression Index — water-stress score'],
      ['PSI', 'Pump Stress Index — mechanical-stress score'],
    ],
    stepsLabel: 'How B turns raw data into fused intelligence',
    steps: [
      ['Step 1', 'Ingest & align', 'A1, A2 and rainfall from InfluxDB, on one shared timeline.'],
      ['Step 2', 'Engineer features', 'Rolling stats, lags, and the WAI / PSI composite indices.'],
      ['Step 3', 'Test relationships', 'Granger causality and cross-correlation: does water lead metal?'],
      ['Step 4', 'Deliver', 'One fused, feature-rich dataset handed to Component C.'],
    ],
    adds: [
      ['One fused pipeline', 'Mechanical, water-quality and real rainfall data in one feature pipeline.'],
      ['Composite stress indices', 'WAI and PSI reduce many raw readings to two interpretable scores.'],
      ['Statistically tested timing', 'Turns two sensing layers into one predictive signal.'],
    ],
    metric: ['2', 'interpretable stress indices'],
  },
  {
    id: 'c',
    code: 'C',
    short: 'ML engine',
    title: 'Anomaly Detection, RUL Estimation & Failure-Mode Classification',
    owner: 'Sanjana P V A',
    ownerId: 'IT23306554',
    tagline: 'The predictive brain — early warning, time to failure, and why.',
    question:
      'Does fusing water-quality data with mechanical sensor data produce a statistically significant improvement in predicting pump failure timing and cause?',
    context:
      'Staged deliberately: Stage 1 needs only healthy operating data, which NWSDB has plenty of — not the rare failure examples an end-to-end model would need.',
    signalsLabel: 'Predictions produced',
    signals: [
      ['Anomaly alert', 'Normal / Watch / Warning / Critical'],
      ['RUL countdown', 'Days remaining, with a confidence range'],
      ['Mechanical cause', 'Wear-driven degradation'],
      ['Chemical cause', 'Water-driven degradation'],
    ],
    stepsLabel: 'How it makes a prediction',
    steps: [
      ['Stage 1', 'Anomaly detection', 'A CNN-LSTM autoencoder learns healthy behaviour and flags drift as reconstruction error.'],
      ['Stage 2', 'RUL estimation', 'Tracks the drift over time — the failure threshold shifts with water quality.'],
      ['Stage 3', 'Failure mode', 'A shared encoder decides: mechanical wear or chemical damage.'],
    ],
    adds: [
      ['A gap no reviewed study closes', 'Of 25 papers reviewed, none combines mechanical and water-chemistry sensing for RUL and cause.'],
      ['Built for scarce failure data', 'Unsupervised-first: only healthy operating data is needed to start.'],
      ['A conditioned RUL', 'Poorer water quality means the model expects failure sooner.'],
    ],
    metric: ['α = 0.05', 'significance across test folds'],
  },
]
