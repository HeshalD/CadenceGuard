"""Sensor health checks on synthetic readings. No database and no InfluxDB: the checks are pure functions."""

import math
import random
from datetime import datetime, timedelta, timezone

import pytest

from app.platform_services.alerts import health
from app.platform_services.alerts.sensors import BY_KEY, SENSORS, fields_of, watched_fields

NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)
rng = random.Random(7)


def series(value=None, *, minutes=16, step=30, end_age=0, fn=None):
    """Readings every `step` seconds going back `minutes`, newest `end_age` seconds before NOW."""
    out = []
    t = NOW - timedelta(seconds=end_age)
    n = int(minutes * 60 / step)
    for i in range(n):
        ts = t - timedelta(seconds=step * i)
        v = fn(i) if fn else value
        out.append((ts, v))
    return sorted(out)


def alive(sensor, base=None):
    """Plausible, varying readings for every field of a sensor."""
    b = base if base is not None else (sensor.lo + sensor.hi) / 10
    data = {}
    for f in sensor.fields:
        data[f] = series(fn=lambda i, b=b: b * (1 + 0.01 * math.sin(i)) + rng.random() * 0.001 * (b or 1))
    for f in sensor.flag_fields:
        data[f] = series(1.0)
    return data


def everything():
    data = {}
    for s in SENSORS:
        data.update(alive(s, {"temperature": 21.3, "ph": 7.2, "current": 1300, "tds": 200}.get(s.key)))
    return data


def codes(findings):
    return sorted((f.code, f.sensor or f.node) for f in findings)


def test_healthy_pump_has_no_findings() -> None:
    assert health.check_pump(everything(), NOW) == []


def test_the_registry_covers_nine_sensors_and_every_field_is_unique() -> None:
    assert len(SENSORS) == 9
    assert sorted(s.key for s in SENSORS) == sorted(
        ["accelerometer", "current", "ae", "mic", "temperature", "ph", "turbidity", "tds", "flow"]
    )
    for m in ("mech", "water"):
        fs = fields_of(m)
        assert len(fs) == len(set(fs))


def test_counters_get_no_learned_baseline() -> None:
    watched = {f for fields in watched_fields().values() for f in fields}
    assert "ae_cps" not in watched and "flow_pulses" not in watched and "temp_c" in watched


# ------------------------------------------------------------------ silent


def test_silence_is_reported_after_five_minutes() -> None:
    data = everything()
    data["temp_c"] = series(21.3, end_age=301)  # last reading 5 minutes ago
    fs = health.check_pump(data, NOW)
    assert codes(fs) == [("sensor_silent", "temperature")]
    assert fs[0].severity == "critical"


def test_four_minutes_of_silence_is_not_yet_a_problem() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 21.3 + 0.0625 * (i % 5), end_age=240)
    assert health.check_pump(data, NOW) == []


def test_a_sensor_with_no_data_at_all_is_silent() -> None:
    data = everything()
    data["ph"] = []
    assert ("sensor_silent", "ph") in codes(health.check_pump(data, NOW))


def test_one_dead_axis_makes_the_accelerometer_silent() -> None:
    data = everything()
    data["accel_y_rms"] = []
    fs = [f for f in health.check_pump(data, NOW) if f.code == "sensor_silent"]
    assert len(fs) == 1 and fs[0].detail["fields"] == ["accel_y_rms"]


def test_a_silent_sensor_raises_nothing_else() -> None:
    data = everything()
    data["temp_c"] = series(-127.0, end_age=400)
    assert codes(health.check_pump(data, NOW)) == [("sensor_silent", "temperature")]


def test_a_whole_silent_esp32_is_one_device_alert_not_one_per_sensor() -> None:
    data = everything()
    for f in fields_of("water"):
        data[f] = []
    fs = health.check_pump(data, NOW)
    assert codes(fs) == [("device_offline", "a2")]
    assert fs[0].severity == "critical" and "4 sensors" in fs[0].message


def test_one_silent_sensor_on_a_working_device_is_not_a_device_alert() -> None:
    data = everything()
    data["flow_pulses"] = []
    assert codes(health.check_pump(data, NOW)) == [("sensor_silent", "flow")]


# ------------------------------------------------------------------ stuck


def test_a_value_that_never_changes_is_stuck() -> None:
    data = everything()
    data["temp_c"] = series(21.3125)
    fs = health.check_pump(data, NOW)
    assert codes(fs) == [("sensor_stuck", "temperature")]
    assert fs[0].severity == "critical" and fs[0].value == 21.3125


def test_a_value_that_moves_a_little_is_not_stuck() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 21.3125 + (0.0625 if i == 7 else 0))
    assert health.check_pump(data, NOW) == []


def test_too_few_readings_cannot_prove_a_sensor_is_stuck() -> None:
    data = everything()
    data["temp_c"] = series(21.3, minutes=16, step=120)  # only 8 readings
    assert health.check_pump(data, NOW) == []


@pytest.mark.parametrize("key,field", [("ae", "ae_cps"), ("flow", "flow_pulses")])
def test_event_counters_may_sit_at_zero_without_being_stuck(key, field) -> None:
    data = everything()
    data[field] = series(0.0)
    assert health.check_pump(data, NOW) == []


# ------------------------------------------------------------------ impossible


def test_out_of_range_for_the_whole_period_is_impossible() -> None:
    data = everything()
    data["ph"] = series(fn=lambda i: 15.0 + i * 0.001)
    fs = health.check_pump(data, NOW)
    assert codes(fs) == [("sensor_impossible", "ph")]
    assert fs[0].severity == "warning"


@pytest.mark.parametrize("value", [-127.0, 85.0])
def test_a_disconnected_or_glitching_thermometer_is_impossible(value) -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: value)
    assert ("sensor_impossible", "temperature") in codes(health.check_pump(data, NOW))


def test_an_adc_pinned_to_its_rail_is_impossible() -> None:
    data = everything()
    data["tds_raw"] = series(fn=lambda i: 4095.0)
    assert ("sensor_impossible", "tds") in codes(health.check_pump(data, NOW))


def test_one_bad_window_is_not_enough() -> None:
    data = everything()
    # Bad only in the newest 5 minutes.
    data["ph"] = series(fn=lambda i: 16.0 if i < 10 else 7.2 + 0.001 * i)
    assert health.check_pump(data, NOW) == []


def test_a_single_glitch_per_window_is_ignored() -> None:
    data = everything()
    data["ph"] = series(fn=lambda i: 16.0 if i % 10 == 0 else 7.2 + 0.001 * i)
    assert health.check_pump(data, NOW) == []


def test_not_a_number_is_impossible() -> None:
    data = everything()
    data["ph"] = series(fn=lambda i: float("nan"))
    assert ("sensor_impossible", "ph") in codes(health.check_pump(data, NOW))


# ------------------------------------------------------------------ invalid / uncalibrated


def test_a_false_valid_flag_is_reported() -> None:
    data = everything()
    data["turbidity_valid"] = series(0.0)
    fs = health.check_pump(data, NOW)
    assert codes(fs) == [("sensor_invalid", "turbidity")]


def test_a_false_calibrated_flag_is_reported_separately() -> None:
    data = everything()
    data["ph_calibrated"] = series(0.0)
    assert codes(health.check_pump(data, NOW)) == [("sensor_uncalibrated", "ph")]


def test_flow_is_never_judged_on_calibration() -> None:
    assert BY_KEY["flow"].calibrated_flag is None
    data = everything()
    data["flow_calibrated"] = series(0.0)  # present in the data, deliberately not watched
    assert health.check_pump(data, NOW) == []


def test_a_flag_that_flickers_is_not_reported() -> None:
    data = everything()
    data["ph_valid"] = series(fn=lambda i: 0.0 if i % 6 == 0 else 1.0)
    assert health.check_pump(data, NOW) == []


# ------------------------------------------------------------------ abnormal


def baselines(**kw):
    return {f: v for f, v in kw.items()}


def test_far_from_its_own_normal_for_15_minutes_is_abnormal() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 45.0 + 0.001 * i)
    fs = health.check_pump(data, NOW, {"temp_c": (21.3, 0.2)})
    assert codes(fs) == [("sensor_abnormal", "temperature")]
    assert fs[0].severity == "warning" and fs[0].detail["z"] > 4


def test_a_drop_is_abnormal_too() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 5.0 + 0.001 * i)
    fs = health.check_pump(data, NOW, {"temp_c": (21.3, 0.2)})
    assert "below" in fs[0].message


def test_without_a_baseline_nothing_is_abnormal() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 45.0 + 0.001 * i)
    assert health.check_pump(data, NOW, {}) == []


def test_a_short_excursion_is_not_abnormal() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 45.0 + 0.001 * i if i < 12 else 21.3 + 0.001 * i)  # only the last 6 min
    assert health.check_pump(data, NOW, {"temp_c": (21.3, 0.2)}) == []


def test_normal_wobble_inside_the_usual_spread_is_not_abnormal() -> None:
    data = everything()
    data["temp_c"] = series(fn=lambda i: 22.0 + 0.001 * i)
    assert health.check_pump(data, NOW, {"temp_c": (21.3, 0.5)}) == []


def test_a_nearly_constant_baseline_does_not_make_every_wobble_abnormal() -> None:
    # MAD of 0: the scale floor (2% of the median) keeps a 1% change from being "infinitely" abnormal.
    data = everything()
    data["temp_c"] = series(fn=lambda i: 21.5 + 0.001 * i)
    assert health.check_pump(data, NOW, {"temp_c": (21.3, 0.0)}) == []


def test_counters_are_not_checked_against_a_baseline() -> None:
    data = everything()
    data["flow_pulses"] = series(fn=lambda i: 500.0 + i)
    assert health.check_pump(data, NOW, {"flow_pulses": (0.0, 0.0)}) == []


def test_an_impossible_reading_is_not_also_reported_as_abnormal() -> None:
    data = everything()
    data["ph"] = series(fn=lambda i: 15.0 + 0.001 * i)
    fs = health.check_pump(data, NOW, {"ph": (7.2, 0.1)})
    assert codes(fs) == [("sensor_impossible", "ph")]


# ------------------------------------------------------------------ baselines


def test_baseline_needs_two_days_of_history() -> None:
    assert health.compute_baseline([20.0] * (health.BASELINE_MIN_SAMPLES - 1)) is None


def test_baseline_is_robust_to_outliers() -> None:
    values = [20.0 + 0.1 * (i % 5) for i in range(700)] + [900.0] * 20
    med, mad = health.compute_baseline(values)
    assert 20.0 <= med <= 20.5 and mad < 1


def test_baseline_ignores_non_finite_values() -> None:
    values = [20.0 + 0.1 * (i % 5) for i in range(700)] + [float("nan")] * 50
    assert health.compute_baseline(values) is not None


# ------------------------------------------------------------------ misc


def test_finding_keys_are_stable_so_alerts_deduplicate() -> None:
    a = health.check_pump({**everything(), "temp_c": series(21.3125)}, NOW)
    b = health.check_pump({**everything(), "temp_c": series(21.3125)}, NOW + timedelta(seconds=10))
    assert [f.key for f in a] == [f.key for f in b] == ["sensor_stuck:temperature"]
