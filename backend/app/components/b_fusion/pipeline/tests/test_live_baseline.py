import json

import numpy as np
import pandas as pd
import pytest

import build_baseline_from_influx as bb
import live_pipeline as lp

START = pd.Timestamp("2026-01-02T00:00:00Z")


def synth(n_bins, tds_missing_every=None):
    """Raw A1/A2 messages for n_bins bins, 10 per bin, mildly varying values."""
    n = n_bins * 10
    idx = pd.date_range(START + pd.Timedelta(seconds=30), periods=n, freq="30s", tz="UTC")
    wave = np.sin(np.arange(n) / 50.0)
    mech = pd.DataFrame({"temp_c": 40 + wave, "accel_x_std": 0.03 + 0.001 * wave, "accel_y_std": 0.04,
                         "accel_z_std": 0.0, "current_rms_raw": 1000 + 10 * wave}, index=idx)
    water = pd.DataFrame({"ph": 7.5 + 0.1 * wave, "turbidity_ntu": 2 + 0.1 * wave, "tds_ppm": 150 + wave,
                          "ph_valid": True, "turbidity_valid": True, "tds_valid": True,
                          "ph_calibrated": True, "turbidity_calibrated": True, "tds_calibrated": True}, index=idx)
    if tds_missing_every:
        bins = (np.arange(n) // 10)
        water.loc[bins % tds_missing_every == 0, "tds_ppm"] = np.nan
    return mech, water


def reader(mech, water):
    def read_fn(measurement, a, b):
        df = mech if measurement == "mech" else water
        return df[(df.index >= a) & (df.index < b)]
    return read_fn


def test_refuses_below_min_bins_and_names_the_numbers():
    mech, water = synth(20)
    with pytest.raises(bb.BaselineTooSmall, match=r"only 20 usable.*--min-bins is 4032"):
        bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=100), "p1", "badulla", bb.DEFAULT_MIN_BINS)


def test_default_min_bins_is_14_days():
    assert bb.DEFAULT_MIN_BINS == 4032 == 14 * 288


def test_builds_when_enough_bins_and_records_metadata():
    mech, water = synth(40)
    out = bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=200), "p1", "badulla", 40)
    assert out["n_bins"] == 40
    assert out["wai_components"] == ["pH_dev", "turbidity", "tds"]
    assert out["fv"] == "v1" and out["pump_id"] == "p1"
    assert out["units"]["current"] == "adc_counts" and out["units"]["vibration"] == "g"
    assert out["period_start"].startswith("2026-01-02 00:00:00") and out["period_stop"].startswith("2026-01-02 03:20:00")
    assert not out["placeholder_pump_id"]
    assert out["stats"]["pH_dev"]["mean"] == pytest.approx(0.5, abs=0.1)
    assert all(s["std"] > 0 for s in out["stats"].values())
    json.dumps(out)                                       # serialisable


def test_only_bins_with_every_input_count():
    mech, water = synth(40, tds_missing_every=2)          # tds missing in every other bin
    with pytest.raises(bb.BaselineTooSmall, match="only 20 usable"):
        bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=200), "p1", "badulla", 40)


def test_no_forward_fill_in_baseline_counting():
    mech, water = synth(40)
    water = water[~((water.index >= START + pd.Timedelta(minutes=50)) &
                    (water.index < START + pd.Timedelta(minutes=70)))]       # 4-bin water outage
    with pytest.raises(bb.BaselineTooSmall):
        bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=200), "p1", "badulla", 40)


def test_placeholder_flag_recorded():
    mech, water = synth(10)
    out = bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=50), "test", "badulla", 10)
    assert out["placeholder_pump_id"] is True


def test_refusal_writes_nothing_and_never_touches_synthetic_baseline(tmp_path, monkeypatch):
    target = tmp_path / "baseline_stats_real.json"
    monkeypatch.setenv("INFLUX_TOKEN", "x")
    import influx_v2_io as io
    monkeypatch.setattr(io, "get_client", lambda: object())
    monkeypatch.setattr(io, "health_check", lambda c: (True, "ok"))
    mech, water = synth(20)
    monkeypatch.setattr(io, "read_measurement",
                        lambda m, a, b, p, s, client=None: reader(mech, water)(m, a, b))
    with pytest.raises(SystemExit) as exc:
        bb.main(["--start", "2026-01-02T00:00:00Z", "--stop", "2026-01-02T01:40:00Z", "--out", str(target)])
    assert "Refusing" in str(exc.value) and not target.exists()
    with pytest.raises(SystemExit, match="synthetic"):
        bb.main(["--start", "2026-01-02", "--stop", "2026-01-03", "--out", str(tmp_path / "baseline_stats.json")])


def test_existing_baseline_not_overwritten_without_flag(tmp_path):
    target = tmp_path / "b.json"
    target.write_text("{}")
    with pytest.raises(SystemExit, match="--overwrite"):
        bb.main(["--start", "2026-01-02", "--stop", "2026-01-03", "--out", str(target)])
    assert target.read_text() == "{}"


def test_baseline_roundtrips_into_the_pipeline(tmp_path):
    mech, water = synth(40)
    out = bb.build(reader(mech, water), START, START + pd.Timedelta(minutes=200), "p1", "badulla", 40)
    p = tmp_path / "b.json"
    p.write_text(json.dumps(out))
    loaded = lp.load_baseline_real(p)
    row = lp.process_window(mech, water, None, START, START + lp.BIN, loaded, pump_id="p1").iloc[0]
    assert row["wai_available"] and row["psi_available"] and row["baseline_available"]
    assert lp.load_baseline_real(tmp_path / "missing.json") is None
