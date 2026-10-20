import numpy as np
import pandas as pd
import pytest

import field_map as fm
import live_pipeline as lp
import settings_live as cfg

T0 = pd.Timestamp("2026-01-02T10:00:00Z")      # a bin boundary


def msgs(start, n, **cols):
    """n messages at 30 s cadence whose timestamps are start+30s, start+60s, ... (end-of-window ts)."""
    idx = pd.date_range(pd.Timestamp(start) + pd.Timedelta(seconds=30), periods=n, freq="30s", tz="UTC")
    return pd.DataFrame({k: v for k, v in cols.items()}, index=idx)


def mech(start, n, **over):
    base = dict(temp_c=40.0, accel_x_std=0.03, accel_y_std=0.04, accel_z_std=0.0, current_rms_raw=1000.0)
    base.update(over)
    return msgs(start, n, **base)


def water(start, n, calibrated=False, **over):
    base = dict(ph_valid=True, ph_calibrated=calibrated, turbidity_valid=True, turbidity_calibrated=calibrated,
                tds_valid=True, tds_calibrated=calibrated, ph_raw=2000.0, flow_pulses=10.0)
    if calibrated:
        base.update(ph=8.0, turbidity_ntu=3.0, tds_ppm=150.0)
    base.update(over)
    return msgs(start, n, **base)


BASELINE = {"fv": "v1", "wai_components": ["pH_dev", "turbidity", "tds"],
            "psi_components": ["vibration", "temperature", "current"],
            "stats": {"pH_dev": {"mean": 0.5, "std": 0.5}, "turbidity": {"mean": 1.0, "std": 1.0},
                      "tds": {"mean": 100.0, "std": 50.0}, "vibration": {"mean": 0.04, "std": 0.01},
                      "temperature": {"mean": 38.0, "std": 2.0}, "current": {"mean": 900.0, "std": 100.0}}}


# ------------------------------------------------------------------ resampling + message counts (point 3)
def test_resample_to_5min_grid_label_is_bin_start(load_fixture):
    m = fm.map_mech(load_fixture("mech_basic.csv"))
    vals, n, _ = lp.bin_messages(m, pd.Timestamp("2026-01-01T10:00:00Z"), pd.Timestamp("2026-01-01T10:10:00Z"))
    assert list(vals.index) == [pd.Timestamp("2026-01-01T10:00:00Z"), pd.Timestamp("2026-01-01T10:05:00Z")]
    assert str(vals.index.tz) == "UTC"
    assert list(n) == [10.0, 10.0]          # ts 10:00:30..10:05:00 -> shifted -30s -> bin 10:00 (10 msgs)
    assert vals["temperature"].tolist() == [40.0, 40.0]
    assert vals["vibration"].iloc[0] == pytest.approx(0.05)


def test_flow_pulses_summed_others_averaged(load_fixture):
    w = fm.map_water(load_fixture("water_uncalibrated.csv"))
    vals, _, _ = lp.bin_messages(w, pd.Timestamp("2026-01-01T10:00:00Z"), pd.Timestamp("2026-01-01T10:10:00Z"))
    assert vals["flow_pulses"].iloc[0] == 100.0            # 10 msgs x 10
    assert vals["ph_raw"].iloc[0] == 2000.0                # mean


def test_column_nan_below_min_msgs_but_n_msgs_still_reported():
    m = fm.map_mech(mech(T0, 5))                           # only 5 of 10 messages
    vals, n, _ = lp.bin_messages(m, T0, T0 + lp.BIN)
    assert n.iloc[0] == 5.0 and vals["temperature"].isna().all()
    m6 = fm.map_mech(mech(T0, 6))
    vals6, n6, _ = lp.bin_messages(m6, T0, T0 + lp.BIN)
    assert n6.iloc[0] == 6.0 and vals6["temperature"].iloc[0] == 40.0


def test_min_msgs_is_per_field():
    w = water(T0, 10, calibrated=True)
    w.loc[w.index[:5], "ph"] = np.nan                      # ph in only 5 of 10 messages
    vals, _, _ = lp.bin_messages(fm.map_water(w), T0, T0 + lp.BIN)
    assert np.isnan(vals["pH"].iloc[0]) and vals["turbidity"].iloc[0] == 3.0


def test_n_msgs_columns_in_output():
    out = lp.process_window(mech(T0, 10), water(T0, 10), None, T0, T0 + lp.BIN, None)
    assert out["n_msgs_mech"].iloc[0] == 10.0 and out["n_msgs_water"].iloc[0] == 10.0
    assert out["n_msgs_mech"].dtype == "float64"


# ------------------------------------------------------------------ completeness gate (point 2)
NOW_EARLY = pd.Timestamp("2026-01-02T10:05:30Z")


def test_bin_incomplete_when_a_stream_has_not_reached_bin_end():
    e = lp.completed_end(T0 + pd.Timedelta(minutes=5), T0 + pd.Timedelta(minutes=4, seconds=30), NOW_EARLY)
    assert e <= T0                                          # water newest 10:04:30 < 10:05:00 -> bin 10:00 open


def test_bin_complete_when_both_streams_reached_bin_end():
    e = lp.completed_end(T0 + pd.Timedelta(minutes=5), T0 + pd.Timedelta(minutes=5), NOW_EARLY)
    assert e == T0 + lp.BIN


def test_grace_finalizes_when_one_node_is_offline():
    now = T0 + lp.BIN + pd.Timedelta(seconds=cfg.GRACE_S)   # exactly bin_end + GRACE
    assert lp.completed_end(T0 + pd.Timedelta(minutes=5), T0 - pd.Timedelta(hours=3), now) == T0 + lp.BIN
    just_before = now - pd.Timedelta(seconds=1)
    assert lp.completed_end(T0 + pd.Timedelta(minutes=5), T0 - pd.Timedelta(hours=3), just_before) <= T0


def test_stream_with_no_data_at_all_only_grace_can_finalize():
    now = T0 + pd.Timedelta(hours=2)
    assert lp.completed_end(None, now, now) == (now - lp.GRACE).floor("5min")
    assert lp.completed_end(None, None, T0 + pd.Timedelta(seconds=10)) <= T0


def test_historical_bins_are_complete():
    now = T0 + pd.Timedelta(days=3)
    assert lp.completed_end(T0, T0, now) == (now - lp.GRACE).floor("5min")


def test_silent_stream_gives_nan_for_its_columns_only():
    out = lp.process_window(mech(T0, 10), None, None, T0, T0 + lp.BIN, None)
    assert out["temperature"].iloc[0] == 40.0 and np.isnan(out["pH"].iloc[0])
    assert out["n_msgs_water"].iloc[0] == 0.0


# ------------------------------------------------------------------ forward fill limit
def test_ffill_limit_two_bins():
    # one good bin followed by 4 empty bins
    out = lp.process_window(mech(T0, 10), water(T0, 10), None, T0, T0 + 5 * lp.BIN, None)
    assert out["temperature"].iloc[:3].tolist() == [40.0, 40.0, 40.0]        # bin + 2 filled
    assert out["temperature"].iloc[3:].isna().all()
    assert out["n_msgs_mech"].iloc[1] == 0.0                                  # filled values are not messages
    assert cfg.FFILL_LIMIT_BINS == 2


def test_passthrough_columns_are_not_forward_filled():
    out = lp.process_window(mech(T0, 10, accel_x_mean=0.2), None, None, T0, T0 + 3 * lp.BIN, None)
    assert out["accel_x_mean"].iloc[0] == pytest.approx(0.2) and out["accel_x_mean"].iloc[1:].isna().all()


# ------------------------------------------------------------------ short history, empty input
def test_short_history_gives_nan_features_not_a_crash():
    out = lp.process_window(mech(T0, 20), water(T0, 20), None, T0, T0 + 2 * lp.BIN, None)
    assert len(out) == 2
    assert out["temperature_roll_mean_6h"].isna().all() and out["temperature_roll_mean_1h"].isna().all()
    assert out["pH_lag_1d"].isna().all() and out["rainfall_mm_lag_1d"].isna().all()


def test_rolling_available_once_enough_history_exists():
    start = T0 + pd.Timedelta(hours=2)
    m = pd.concat([mech(T0 - pd.Timedelta(hours=10) + pd.Timedelta(minutes=5 * i), 10,
                        temp_c=40.0 + i % 3) for i in range(0, 12 * 10 + 24)])
    out = lp.process_window(m, None, None, start, start + lp.BIN, None)
    assert np.isfinite(out["temperature_roll_mean_1h"].iloc[0])
    assert np.isfinite(out["temperature_roll_std_1h"].iloc[0])


def test_all_empty_inputs_do_not_crash():
    empty = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC"))
    out = lp.process_window(empty, None, pd.DataFrame(), T0, T0 + 3 * lp.BIN, None)
    assert len(out) == 3 and str(out.index.tz) == "UTC"
    assert out["temperature"].isna().all()
    assert not out[lp.FLAG_COLUMNS[:4]].any().any()
    assert out["water_aggression_index"].isna().all()


def test_end_not_after_start_returns_empty():
    assert lp.process_window(None, None, None, T0, T0, None).empty


# ------------------------------------------------------------------ availability flags (task D) + WAI/PSI (point 4)
def test_flags_uncalibrated_no_baseline():
    out = lp.process_window(mech(T0, 10), water(T0, 10), None, T0, T0 + lp.BIN, None)
    row = out.iloc[0]
    assert not row["wai_available"] and not row["psi_available"] and not row["baseline_available"]
    assert not row["calibrated_inputs"] and row["placeholder_pump_id"] and not row["weather_available"]
    assert np.isnan(row["water_aggression_index"]) and np.isnan(row["pump_stress_index"])
    assert row["wai_components_used"] == 0.0
    assert all(out[c].dtype == bool for c in lp.FLAG_COLUMNS)
    assert out["pH"].isna().all() and "ph" not in out.columns


def test_calibrated_with_baseline_gives_wai_and_psi():
    out = lp.process_window(mech(T0, 10), water(T0, 10, calibrated=True), None, T0, T0 + lp.BIN, BASELINE)
    row = out.iloc[0]
    # pH_dev=1.0 -> (1-.5)/.5=1 ; turbidity (3-1)/1=2 ; tds (150-100)/50=1  -> mean 4/3
    assert row["water_aggression_index"] == pytest.approx(4 / 3)
    assert row["wai_available"] and row["calibrated_inputs"] and row["baseline_available"]
    assert row["wai_components_used"] == 3.0
    # vib .05 -> 1 ; temp 40 -> 1 ; current 1000 -> 1
    assert row["pump_stress_index"] == pytest.approx(1.0) and row["psi_available"]


def test_wai_requires_all_components():
    w = water(T0, 10, calibrated=True)
    w = w.drop(columns=["tds_ppm"])                                      # tds absent
    row = lp.process_window(mech(T0, 10), w, None, T0, T0 + lp.BIN, BASELINE).iloc[0]
    assert np.isnan(row["water_aggression_index"]) and not row["wai_available"]
    assert row["wai_components_used"] == 2.0 and not row["calibrated_inputs"]
    assert row["psi_available"]                                          # PSI independent of water


def test_wai_uses_exactly_the_baseline_component_list():
    b = dict(BASELINE, wai_components=["pH_dev", "turbidity"])
    w = water(T0, 10, calibrated=True).drop(columns=["tds_ppm"])
    row = lp.process_window(mech(T0, 10), w, None, T0, T0 + lp.BIN, b).iloc[0]
    assert row["water_aggression_index"] == pytest.approx(1.5)          # (1 + 2) / 2
    assert row["wai_components_used"] == 2.0


def test_baseline_missing_keys_or_zero_std_means_unavailable():
    bad = {"wai_components": ["pH_dev", "turbidity", "tds"], "stats": {"pH_dev": {"mean": 0, "std": 0}}}
    row = lp.process_window(mech(T0, 10), water(T0, 10, calibrated=True), None, T0, T0 + lp.BIN, bad).iloc[0]
    assert not row["baseline_available"] and np.isnan(row["water_aggression_index"])
    assert not np.isinf(row[["water_aggression_index", "pump_stress_index"]].astype(float)).any()


def test_placeholder_flag_follows_pump_id(monkeypatch):
    out = lp.process_window(mech(T0, 10), None, None, T0, T0 + lp.BIN, None, pump_id="p7")
    assert not out["placeholder_pump_id"].iloc[0]
    assert lp.process_window(mech(T0, 10), None, None, T0, T0 + lp.BIN, None)["placeholder_pump_id"].iloc[0]


# ------------------------------------------------------------------ calibrated_inputs (point 5)
def test_calibrated_inputs_needs_min_msgs_for_each_of_three():
    w = water(T0, 10, calibrated=True)
    assert lp.process_window(None, w, None, T0, T0 + lp.BIN, None)["calibrated_inputs"].iloc[0]
    w2 = w.copy()
    w2.loc[w2.index[:5], "tds_ppm"] = np.nan                             # tds in only 5 messages
    assert not lp.process_window(None, w2, None, T0, T0 + lp.BIN, None)["calibrated_inputs"].iloc[0]


def test_cal_rev_change_inside_bin_clears_calibrated_inputs():
    w = water(T0, 10, calibrated=True, cal_rev=1.0)
    assert lp.process_window(None, w, None, T0, T0 + lp.BIN, None)["calibrated_inputs"].iloc[0]
    w.loc[w.index[5:], "cal_rev"] = 2.0
    out = lp.process_window(None, w, None, T0, T0 + lp.BIN, None)
    assert not out["calibrated_inputs"].iloc[0] and "cal_rev" in out.columns


def test_calibrated_inputs_is_not_derived_from_wai_components_used():
    # forward-filled calibrated values keep WAI available but are NOT calibrated inputs
    w = water(T0, 10, calibrated=True)
    out = lp.process_window(mech(T0, 10), w, None, T0, T0 + 2 * lp.BIN, BASELINE)
    assert out["calibrated_inputs"].tolist() == [True, False]
    assert out["wai_components_used"].tolist() == [3.0, 3.0] and out["wai_available"].tolist() == [True, True]


# ------------------------------------------------------------------ weather
def test_weather_by_local_day_and_availability():
    weather = pd.DataFrame({"rainfall_mm": [5.0], "temperature_max_c": [28.0], "temperature_min_c": [20.0],
                            "humidity_mean_pct": [80.0]}, index=pd.DatetimeIndex(["2026-01-02"]))
    out = lp.process_window(mech(T0, 10), None, weather, T0, T0 + lp.BIN, None)
    assert out["rainfall_mm"].iloc[0] == 5.0 and out["weather_available"].iloc[0]
    out2 = lp.process_window(mech(T0, 10), None, weather.rename(index={pd.Timestamp("2026-01-02"): pd.Timestamp("2026-01-05")}),
                             T0, T0 + lp.BIN, None)
    assert np.isnan(out2["rainfall_mm"].iloc[0]) and not out2["weather_available"].iloc[0]


def test_whole_number_weather_values_stay_float_and_pass_the_schema(tmp_path):
    # Open-Meteo humidity is a whole number (e.g. 83); read from CSV it is int64
    csv = tmp_path / "w.csv"
    csv.write_text("date,rainfall_mm,temperature_max_c,temperature_min_c,humidity_mean_pct\n"
                   "2026-01-02,2,30,20,83\n")
    weather = lp.load_weather(csv)
    assert weather["humidity_mean_pct"].dtype.kind == "i"          # the trap
    out = lp.process_window(mech(T0, 10), water(T0, 10), weather, T0, T0 + lp.BIN, None)
    assert out["weather_available"].iloc[0]
    for col in out.columns.difference(lp.FLAG_COLUMNS):
        assert out[col].dtype == "float64", col
    import influx_v2_writer as iw
    iw.verify_columns(out)
    assert len(iw.build_points(out, "badulla", "p1")) == 1


def test_feature_names_match_existing_pipeline():
    out = lp.process_window(mech(T0, 10), None, None, T0, T0 + lp.BIN, None)
    expected = [f"{c}_{k}_{w}" for c in lp.ROLLING_COLUMNS for w in ("1h", "6h") for k in ("roll_mean", "roll_std")]
    expected += [f"{c}_lag_1d" for c in lp.LAG_COLUMNS] + ["water_aggression_index", "pump_stress_index"]
    assert set(expected) <= set(out.columns) and len(expected) == 29
