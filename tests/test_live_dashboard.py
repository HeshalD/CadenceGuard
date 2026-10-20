"""Headless checks of frontend/app.py with Streamlit's AppTest (no browser, no InfluxDB)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest

import live_pipeline as lp
import paths
import run_pipeline_live as rl

APP = str(Path(__file__).resolve().parent.parent / "frontend" / "app.py")
T0 = pd.Timestamp("2026-01-02T10:00:00Z")
LIVE_RADIO = "Live v2 (data/live)"


def live_csv(tmp_path, pump_id, calibrated):
    idx = pd.date_range(T0 + pd.Timedelta(seconds=30), periods=60, freq="30s", tz="UTC")
    mech = pd.DataFrame({"temp_c": 40.0, "accel_x_std": 0.03, "accel_y_std": 0.04, "accel_z_std": 0.0,
                         "current_rms_raw": 1000.0}, index=idx)
    water = pd.DataFrame({"ph_valid": True, "ph_calibrated": calibrated, "turbidity_valid": True,
                          "turbidity_calibrated": calibrated, "tds_valid": True, "tds_calibrated": calibrated},
                         index=idx)
    baseline = None
    if calibrated:
        water["ph"], water["turbidity_ntu"], water["tds_ppm"] = 8.0, 3.0, 150.0
        baseline = {"wai_components": ["pH_dev", "turbidity", "tds"],
                    "stats": {"pH_dev": {"mean": 0.5, "std": 0.5}, "turbidity": {"mean": 1.0, "std": 1.0},
                              "tds": {"mean": 100.0, "std": 50.0}, "vibration": {"mean": 0.04, "std": 0.01},
                              "temperature": {"mean": 38.0, "std": 2.0}, "current": {"mean": 900.0, "std": 100.0}}}
    feats = lp.process_window(mech, water, None, T0, T0 + 6 * lp.BIN, baseline, pump_id)
    path = tmp_path / "live" / "fused_features.csv"
    rl.append_csv(feats, "badulla", pump_id, path)


def run_app(monkeypatch, tmp_path, radio):
    monkeypatch.setattr(paths, "DATA", tmp_path)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value(radio).run()
    if radio == LIVE_RADIO:
        at.sidebar.checkbox[0].uncheck().run()                # no auto-refresh fragment in tests
    return at


def test_live_mode_placeholder_banner_and_unavailable_indices(monkeypatch, tmp_path):
    live_csv(tmp_path, "test", calibrated=False)
    at = run_app(monkeypatch, tmp_path, LIVE_RADIO)
    assert not at.exception
    assert any("Placeholder data, not for baselines" in w.value for w in at.warning)
    values = {m.label: m.value for m in at.metric}
    assert values["Water Aggression Index"] == "unavailable (not calibrated)"
    assert values["Pump Stress Index"] == "unavailable (not calibrated)"
    assert "nan" not in " ".join(str(v).lower() for v in values.values())


def test_live_mode_real_pump_shows_numbers_and_no_banner(monkeypatch, tmp_path):
    live_csv(tmp_path, "P1", calibrated=True)
    at = run_app(monkeypatch, tmp_path, LIVE_RADIO)
    assert not at.exception
    assert not any("Placeholder data" in w.value for w in at.warning)
    values = {m.label: m.value for m in at.metric}
    assert values["Water Aggression Index"].startswith("+")
    assert values["Pump Stress Index"].startswith("+")


def test_live_mode_without_output_file_is_a_clear_message(monkeypatch, tmp_path):
    at = run_app(monkeypatch, tmp_path, LIVE_RADIO)
    assert not at.exception and any("No live output yet" in e.value for e in at.error)


def test_existing_csv_mode_still_works(monkeypatch, tmp_path):
    idx = pd.date_range("2025-11-24", periods=300, freq="5min", name="timestamp")
    rng = np.random.default_rng(0)
    pd.DataFrame({"pH": 7 + rng.normal(size=300), "turbidity": rng.random(300), "conductivity": rng.random(300),
                  "rainfall_mm": 1.0, "water_aggression_index": rng.normal(size=300),
                  "pump_stress_index": rng.normal(size=300)}, index=idx).to_csv(tmp_path / "featured_dataset.csv")
    at = run_app(monkeypatch, tmp_path, "CSV file (batch)")
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Water Aggression Index"][0] in "+-" and "unavailable" not in values["Water Aggression Index"]
    assert not at.warning or not any("Placeholder" in w.value for w in at.warning)
