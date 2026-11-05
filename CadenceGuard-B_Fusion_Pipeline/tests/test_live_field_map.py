import numpy as np
import pandas as pd
import pytest

import field_map as fm


def test_mech_mapping(load_fixture):
    out = fm.map_mech(load_fixture("mech_basic.csv"))
    assert out["temperature"].iloc[0] == 40.0
    assert out["current"].iloc[0] == 1000.0                    # raw ADC counts, unchanged
    assert fm.UNITS["current"] == "adc_counts" and fm.UNITS["vibration"] == "g"


def test_vibration_is_magnitude_of_axis_std(load_fixture):
    out = fm.map_mech(load_fixture("mech_basic.csv"))
    assert out["vibration"].iloc[0] == pytest.approx(0.05)      # sqrt(0.03^2 + 0.04^2 + 0)


def test_vibration_nan_when_an_axis_is_absent(load_fixture):
    out = fm.map_mech(load_fixture("mech_absent_axis.csv"))
    assert out["vibration"].iloc[0] == pytest.approx(0.05)
    assert np.isnan(out["vibration"].iloc[1])


def test_uncalibrated_water_is_nan_and_raw_never_becomes_ph(load_fixture):
    out = fm.map_water(load_fixture("water_uncalibrated.csv"))
    for col in ("pH", "turbidity", "tds", "conductivity"):
        assert out[col].isna().all()
    assert (out["ph_raw"] == 2000.0).all() and (out["ph_mv"] == 1500.0).all()   # raw kept under own name
    assert "ph" not in out.columns                                                # never invented


def test_calibrated_water_mapped(load_fixture):
    out = fm.map_water(load_fixture("water_calibrated.csv"))
    assert (out["pH"] == 7.5).all() and (out["turbidity"] == 3.0).all() and (out["tds"] == 150.0).all()
    assert out["conductivity"].isna().all()                      # no conductivity exists
    assert "tds_ppm" not in out.columns and "ph" not in out.columns   # consumed, not duplicated


def test_valid_false_gives_nan_even_if_a_value_is_present(load_fixture):
    out = fm.map_water(load_fixture("water_valid_false.csv"))
    assert out["pH"].iloc[0] == 7.5
    assert np.isnan(out["pH"].iloc[1])        # ph_valid False, value present -> NaN
    assert np.isnan(out["pH"].iloc[2])        # field absent -> NaN
    assert out["pH"].iloc[3] == 7.5


def test_calibrated_false_also_masks(load_fixture):
    df = load_fixture("water_calibrated.csv")
    df["tds_calibrated"] = False
    assert fm.map_water(df)["tds"].isna().all()


def test_passthrough_exclusions_and_flags(load_fixture):
    mech = fm.map_mech(load_fixture("mech_basic.csv"))
    for kept in ("accel_x_mean", "accel_x_std", "ae_rms"):
        assert kept in mech.columns
    for dropped in ("temp_c", "seq", "up_s", "current_rms_raw"):
        assert dropped not in mech.columns
    water = fm.map_water(load_fixture("water_calibrated.csv"))
    for dropped in ("window_s", "samples", "ph_n", "tds_n", "ph_valid", "ph_calibrated", "flow_valid"):
        assert dropped not in water.columns
    for kept in ("ph_raw", "ph_mv", "turbidity_raw", "tds_mv", "flow_pulses", "flow_lpm"):
        assert kept in water.columns


def test_passthrough_switch_off(load_fixture):
    mech = fm.map_mech(load_fixture("mech_basic.csv"), passthrough=False)
    assert list(mech.columns) == ["temperature", "vibration", "current"]


def test_cal_rev_is_passed_through_when_present(load_fixture):
    df = load_fixture("water_calibrated.csv")
    df["cal_rev"] = 3.0
    assert "cal_rev" in fm.map_water(df).columns
    assert "cal_rev" not in fm.map_water(load_fixture("water_calibrated.csv")).columns


def test_aggregation_rule():
    assert fm.aggregation_for("flow_pulses") == "sum"
    assert fm.aggregation_for("ph_raw") == "mean"


def test_empty_input_does_not_crash(load_fixture):
    empty = load_fixture("mech_empty.csv")
    assert fm.map_mech(empty).empty
    assert fm.map_water(empty).empty
    assert list(fm.map_water(empty).columns)[:4] == ["pH", "turbidity", "tds", "conductivity"]
