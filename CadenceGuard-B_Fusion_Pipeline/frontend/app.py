"""
app.py  --  CadenceGuard Component B frontend (Streamlit)

Shows the output of the Data Fusion & Feature Engineering pipeline:
  - Pipeline status and phases
  - Live Water Aggression Index (WAI) and Pump Stress Index (PSI)
  - Rainfall vs water quality sensors
  - Cross-correlation preview (rainfall -> water quality -> pump stress)
  - The engineered feature table

Data source:
  InfluxDB (live)  reads the `fused_features` table written by run_pipeline.py
  CSV file (batch) reads featured_dataset_batch.csv (backup if the database fails)

Run from the project folder:
  pip install streamlit plotly
  streamlit run app.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from paths import DATA

import json
import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

st.set_page_config(page_title="CadenceGuard - Component B", layout="wide")

TABLE = "fused_features"
STATE_FILE = DATA / "pipeline_state.json"
CSV_CANDIDATES = [DATA / "featured_dataset.csv", DATA / "featured_dataset_batch.csv"]
LIVE_CSV = DATA / "live" / "fused_features.csv"              # written by run_pipeline_live.py
LIVE_STATE = DATA / "live" / "pipeline_state_live.json"
LIVE_ID_COLUMNS = ["site", "pump_id", "data_source", "fv"]
BIN = pd.Timedelta("5min")
UNAVAILABLE = "unavailable (not calibrated)"

SENSOR_LABELS = {
    "turbidity": "Turbidity",
    "conductivity": "Conductivity",
    "pH": "pH",
    "vibration": "Vibration",
    "temperature": "Pump temperature",
    "current": "Motor current",
    "rainfall_mm": "Rainfall (mm/day)",
    "humidity_mean_pct": "Humidity (%)",
}


# ------------------------------------------------------------------ data loading
@st.cache_resource
def influx_client():
    from influx_io import get_client
    return get_client()


def latest_processed():
    """Newest 5-min bin the pipeline has written (from its state file, else a MAX query)."""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return pd.Timestamp(json.load(f)["next_start"]) - BIN
    result = influx_client().query(f"SELECT MAX(time) AS t FROM {TABLE}").to_pandas()
    value = result["t"].iloc[0]
    if pd.isna(value):
        return None
    return pd.to_datetime(value, utc=True).tz_localize(None)


def load_influx(start, end):
    """Read fused_features in 24h chunks (keeps each query small)."""
    from influx_io import query_table
    client = influx_client()
    chunks, cur = [], start
    while cur < end:
        nxt = min(cur + pd.Timedelta(hours=24), end)
        part = query_table(TABLE, after=cur - pd.Timedelta(seconds=1),
                           up_to=nxt - pd.Timedelta(seconds=1), client=client)
        if not part.empty:
            chunks.append(part)
        cur = nxt
    if not chunks:
        return pd.DataFrame()
    df = pd.concat(chunks)
    return df[~df.index.duplicated(keep="last")].drop(columns=["pump_id"], errors="ignore")


@st.cache_data(show_spinner=False)
def load_csv(path, mtime):
    return pd.read_csv(path, index_col="timestamp", parse_dates=True)


@st.cache_data(show_spinner=False)
def load_live_csv(path, mtime):
    """data/live/fused_features.csv -> frame indexed by naive UTC bin start."""
    df = pd.read_csv(path)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("timestamp"), utc=True)).tz_convert(None)
    return df.sort_index()


def csv_path():
    for p in CSV_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


# ------------------------------------------------------------------ sidebar
st.sidebar.title("CadenceGuard")
st.sidebar.caption("Component B: data fusion and feature engineering")

source = st.sidebar.radio("Data source", ["InfluxDB (live)", "CSV file (batch)", "Live v2 (data/live)"])
IS_LIVE_V2 = source.startswith("Live v2")

hours, auto_refresh, refresh_s, csv_range = 72, False, 10, None
live_pick = {}
if source.startswith("InfluxDB") or IS_LIVE_V2:
    hours = st.sidebar.slider("Time window (hours)", 6, 168, 72, step=6)
    auto_refresh = st.sidebar.checkbox("Auto-refresh", value=True)
    refresh_s = st.sidebar.slider("Refresh every (seconds)", 5, 60, 10, step=5)
    if IS_LIVE_V2 and os.path.exists(LIVE_CSV):
        live_all = load_live_csv(LIVE_CSV, os.path.getmtime(LIVE_CSV))
        if not live_all.empty and {"pump_id", "fv"} <= set(live_all.columns):
            pumps = list(dict.fromkeys(live_all["pump_id"].astype(str)[::-1]))      # newest first
            live_pick["pump_id"] = st.sidebar.selectbox("pump_id", pumps)
            fvs = list(dict.fromkeys(live_all["fv"].astype(str)[::-1]))
            live_pick["fv"] = st.sidebar.selectbox("Feature version (fv)", fvs)
else:
    path = csv_path()
    if path is None:
        st.error("No featured CSV found. Run feature_engineering.py first.")
        st.stop()
    csv_df = load_csv(path, os.path.getmtime(path))
    lo, hi = csv_df.index.min().date(), csv_df.index.max().date()
    default = (max(lo, pd.Timestamp("2025-11-24").date()), min(hi, pd.Timestamp("2025-12-01").date()))
    csv_range = st.sidebar.date_input("Date range", value=default, min_value=lo, max_value=hi)

st.sidebar.markdown("---")
warn = st.sidebar.number_input("Index warning level", value=1.0, step=0.5)
alert = st.sidebar.number_input("Index alert level", value=2.0, step=0.5)
st.sidebar.caption("Demo thresholds in z-score units, not validated limits.")


def level(value):
    if pd.isna(value):
        return "n/a"
    if value >= alert:
        return "High"
    if value >= warn:
        return "Elevated"
    return "Normal"


def get_data():
    """Returns (DataFrame, error message)."""
    try:
        if IS_LIVE_V2:
            if not os.path.exists(LIVE_CSV):
                return None, ("No live output yet (data/live/fused_features.csv). "
                              "Run: python backend\\run_pipeline_live.py --once")
            df = load_live_csv(LIVE_CSV, os.path.getmtime(LIVE_CSV))
            for col, value in live_pick.items():
                df = df[df[col].astype(str) == value]
            if df.empty:
                return df, None
            df = df[df.index >= df.index.max() - pd.Timedelta(hours=hours)]
            return df.drop(columns=LIVE_ID_COLUMNS, errors="ignore"), None
        if source.startswith("InfluxDB"):
            end = latest_processed()
            if end is None:
                return None, "No rows in fused_features yet. Start run_pipeline.py and the replay."
            return load_influx(end - pd.Timedelta(hours=hours), end + BIN), None
        if not isinstance(csv_range, (tuple, list)) or len(csv_range) != 2:
            return None, "Pick an end date in the sidebar."
        start, end = pd.Timestamp(csv_range[0]), pd.Timestamp(csv_range[1]) + pd.Timedelta(days=1)
        return csv_df[(csv_df.index >= start) & (csv_df.index < end)], None
    except Exception as e:
        return None, (f"Could not read data ({type(e).__name__}: {e}). "
                      "Check that the InfluxDB server is running, or switch to the CSV source.")


# ------------------------------------------------------------------ helpers
def thin(df, max_points=6000):
    """Downsample to hourly means for plotting when the window is long."""
    return df if len(df) <= max_points else df.resample("1h").mean()


def cross_corr(x, y, max_hours=72):
    """Correlation between rainfall now and the other series `lag` hours later."""
    rows = []
    for lag in range(0, max_hours * 12 + 1, 12):
        rows.append((lag / 12, x.corr(y.shift(-lag))))
    return pd.DataFrame(rows, columns=["lag_h", "corr"]).dropna()


def index_metric(col, label, name, last, prev, avail_flag, reason):
    """Metric tile; shows 'unavailable (not calibrated)' instead of a number when the index is NaN."""
    value = last[name]
    if pd.isna(value):
        col.metric(label, UNAVAILABLE)
        why = [reason]
        if IS_LIVE_V2 and "baseline_available" in last.index and not bool(last["baseline_available"]):
            why.append("no real baseline yet")
        col.caption("Status: n/a (" + "; ".join(why) + ")")
        return
    delta = None if pd.isna(prev[name]) else f"{value - prev[name]:+.2f}"
    col.metric(label, f"{value:+.2f}", delta, delta_color="inverse")
    col.caption(f"Status: {level(value)}")


def replay_status(df=None):
    st.subheader("Component B pipeline")
    st.code("A1 / A2 sensors + weather  ->  InfluxDB raw tables  ->  [Component B]  ->  "
            "fused_features  ->  Component C (ML)", language=None)
    cols_desc = f"{df.shape[1]} features" if df is not None else "133 features"
    phases = pd.DataFrame([
        ["1. Acquisition", "Open-Meteo rainfall (real) + sensor streams (synthetic for now)",
         "mechanical_raw, waterquality_raw, weather_raw", "Running"],
        ["2. Preprocessing", "Raw rows", "Duplicates removed, impossible values nulled", "Running"],
        ["3. Fusion", "3 sources at different rates", "One aligned 5-minute time grid", "Running"],
        ["4. Feature engineering", "Fused grid",
         f"{cols_desc}: rolling stats, lags, WAI, PSI", "Running"],
        ["5. Storage", "Feature rows", f"{TABLE} table in InfluxDB", "Running"],
    ], columns=["Phase", "Input", "Output", "Status"])
    st.dataframe(phases, hide_index=True, width="stretch")
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            st.caption(f"Pipeline resume point (pipeline_state.json): {json.load(f)['next_start']}")
    st.caption("Indices use fixed baseline statistics (baseline_stats.json), so a row's score "
               "never changes when new data arrives.")


def live_status(df):
    st.subheader("Component B pipeline (live_v2: real InfluxDB 2 data)")
    st.code("A1 / A2 -> InfluxDB 2 (pumps) -> [Component B] -> data/live/fused_features.csv "
            "and InfluxDB 2 (fused_features) -> Component C (ML)", language=None)
    n = len(df)
    flags = [("wai_available", "WAI available"), ("psi_available", "PSI available"),
             ("calibrated_inputs", "Calibrated inputs"), ("baseline_available", "Real baseline"),
             ("weather_available", "Weather")]
    rows = [[label, f"{int(df[c].sum())} / {n}"] for c, label in flags if c in df.columns]
    st.dataframe(pd.DataFrame(rows, columns=["Flag (bins true)", "In window"]), hide_index=True, width="stretch")
    if os.path.exists(LIVE_STATE):
        with open(LIVE_STATE) as f:
            st.caption(f"Pipeline resume point (pipeline_state_live.json): {json.load(f)['next_start']} UTC")
    st.caption("All times are UTC. A value that is not available is shown as a gap, never as 0. "
               "Current is in raw ADC counts and vibration in g. WAI uses TDS (no conductivity sensor) "
               "against a real baseline built with build_baseline_from_influx.py.")


# ------------------------------------------------------------------ main view
def render():
    df, err = get_data()
    if err:
        st.error(err)
        return
    if df is None or df.empty:
        st.warning("No feature rows in the selected window.")
        return
    needed = {"water_aggression_index", "pump_stress_index"}
    if not needed.issubset(df.columns):
        st.error("The data has no WAI/PSI columns. Re-run feature_engineering.py or the pipeline.")
        return

    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    plot_df = thin(df)

    st.title("Data Fusion and Feature Engineering: live view")
    if IS_LIVE_V2 and "placeholder_pump_id" in df.columns and bool(last["placeholder_pump_id"]):
        st.warning("**Placeholder data, not for baselines.** pump_id is still the placeholder `test`; "
                   "these rows must never be used for training or to build a baseline.")
    c1, c2, c3, c4 = st.columns(4)
    index_metric(c1, "Water Aggression Index", "water_aggression_index", last, prev,
                 "wai_available", "needs calibrated pH, turbidity and TDS plus a real baseline")
    index_metric(c2, "Pump Stress Index", "pump_stress_index", last, prev,
                 "psi_available", "needs vibration, temperature and current plus a real baseline")
    c3.metric("Latest 5-min bin", f"{df.index[-1]:%d %b %H:%M}")
    c3.caption(f"{df.index[-1]:%Y}")
    c4.metric("Rows in window", f"{len(df):,}")
    c4.caption(f"{df.index[0]:%d %b %H:%M} to {df.index[-1]:%d %b %H:%M}")

    tab_status, tab_idx, tab_rain, tab_causal, tab_table = st.tabs(
        ["Pipeline", "Indices", "Rain and water quality", "Causal preview", "Feature table"])

    # ---- Pipeline status
    with tab_status:
        if IS_LIVE_V2:
            live_status(df)
        else:
            replay_status(df)

    # ---- Indices
    with tab_idx:
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["water_aggression_index"],
                                 name="Water Aggression Index", mode="lines"))
        fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["pump_stress_index"],
                                 name="Pump Stress Index", mode="lines"))
        fig.add_hline(y=warn, line_dash="dot", annotation_text="warning")
        fig.add_hline(y=alert, line_dash="dash", annotation_text="alert")
        fig.update_layout(height=430, margin=dict(l=10, r=10, t=30, b=10),
                          legend=dict(orientation="h"), yaxis_title="index (z-score units)")
        st.plotly_chart(fig, width="stretch")
        if IS_LIVE_V2:
            st.caption("WAI combines pH deviation, turbidity and TDS (no conductivity sensor). "
                       "PSI combines vibration (g), temperature and motor current (raw ADC counts). "
                       "Gaps mean the index is unavailable.")
        else:
            st.caption("WAI combines pH deviation, turbidity and conductivity. "
                       "PSI combines vibration, temperature and motor current.")

    # ---- Rain and water quality
    with tab_rain:
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        if "rainfall_mm" in plot_df:
            fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df["rainfall_mm"], name="Rainfall (mm/day)",
                                     fill="tozeroy", line_shape="hv", opacity=0.35), secondary_y=True)
        for col in ["turbidity", "conductivity"]:
            if col in plot_df:
                fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df[col], name=SENSOR_LABELS[col],
                                         mode="lines"), secondary_y=False)
        fig.update_yaxes(title_text="sensor value", secondary_y=False)
        fig.update_yaxes(title_text="rainfall (mm/day)", secondary_y=True)
        fig.update_layout(height=400, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h"))
        st.plotly_chart(fig, width="stretch")

        options = [c for c in SENSOR_LABELS if c in plot_df.columns]
        chosen = st.multiselect("Sensors to inspect", options,
                                default=[c for c in ["pH", "vibration", "temperature"] if c in options],
                                format_func=lambda c: SENSOR_LABELS[c])
        if chosen:
            fig2 = make_subplots(rows=len(chosen), cols=1, shared_xaxes=True,
                                 subplot_titles=[SENSOR_LABELS[c] for c in chosen])
            for i, col in enumerate(chosen, start=1):
                fig2.add_trace(go.Scatter(x=plot_df.index, y=plot_df[col], mode="lines",
                                          showlegend=False), row=i, col=1)
            fig2.update_layout(height=200 * len(chosen) + 60, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig2, width="stretch")

    # ---- Causal preview
    with tab_causal:
        st.subheader("Does rainfall lead the other signals?")
        if "rainfall_mm" not in df or df["rainfall_mm"].isna().all() or df["rainfall_mm"].std() == 0 or len(df) < 288:
            st.info("This window needs rainfall variation and at least one day of data. "
                    "Widen the window or pick days that include a rain event.")
        else:
            series = {"turbidity": "Turbidity", "conductivity": "Conductivity",
                      "water_aggression_index": "Water Aggression Index",
                      "pump_stress_index": "Pump Stress Index (control)"}
            fig = go.Figure()
            summary = []
            for col, label in series.items():
                if col in df and df[col].std() > 0:
                    cc = cross_corr(df["rainfall_mm"], df[col])
                    if cc.empty:
                        continue
                    fig.add_trace(go.Scatter(x=cc["lag_h"], y=cc["corr"], name=label, mode="lines+markers"))
                    best = cc.loc[cc["corr"].abs().idxmax()]
                    summary.append([label, f"{best['lag_h']:.0f} h", f"{best['corr']:+.2f}"])
            fig.update_layout(height=400, margin=dict(l=10, r=10, t=30, b=10),
                              xaxis_title="lag after rainfall (hours)",
                              yaxis_title="correlation", legend=dict(orientation="h"))
            st.plotly_chart(fig, width="stretch")
            st.dataframe(pd.DataFrame(summary, columns=["Series", "Strongest lag", "Correlation"]),
                         hide_index=True, width="stretch")
            st.caption("Preview computed on the loaded window only. The Pump Stress Index is the "
                       "control: mechanical data does not depend on rainfall yet, so it should show "
                       "no clear relationship. Full-year Granger causality results come from "
                       "causal_analysis.py.")

    # ---- Feature table
    with tab_table:
        st.subheader(f"Latest rows ({df.shape[1]} columns)")
        st.dataframe(df.tail(30).round(3), width="stretch")


if (source.startswith("InfluxDB") or IS_LIVE_V2) and auto_refresh and hasattr(st, "fragment"):
    st.fragment(run_every=f"{refresh_s}s")(render)()
else:
    render()