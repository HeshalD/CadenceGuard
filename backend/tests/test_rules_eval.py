"""Evaluating stored alert rules against synthetic readings (pure, no database)."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.platform_services.alerts import rules_eval as r

NOW = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


def rule(**over):
    base = dict(agg="last", window_s=300, op="gt", threshold=80.0, for_s=0)
    base.update(over)
    return SimpleNamespace(**base)


def pts(values, step=30):
    """`values` oldest first, the newest at NOW."""
    n = len(values)
    return [(NOW - timedelta(seconds=step * (n - 1 - i)), v) for i, v in enumerate(values)]


def test_latest_value_above_threshold() -> None:
    assert r.evaluate(rule(), pts([70, 75, 85]), NOW) == (True, 85)


def test_latest_value_at_threshold_is_not_above() -> None:
    assert r.evaluate(rule(), pts([70, 80]), NOW)[0] is False
    assert r.evaluate(rule(op="gte"), pts([70, 80]), NOW)[0] is True


@pytest.mark.parametrize(
    "agg,values,expected",
    [("mean", [70, 80, 90], 80), ("max", [70, 95, 60], 95), ("min", [70, 95, 60], 60), ("last", [70, 95, 60], 60)],
)
def test_aggregations(agg, values, expected) -> None:
    assert r.evaluate(rule(agg=agg, threshold=-1e9), pts(values), NOW)[1] == expected


def test_window_only_looks_at_recent_readings() -> None:
    old = [(NOW - timedelta(minutes=30), 999.0)]
    assert r.evaluate(rule(agg="max"), old + pts([10, 20]), NOW) == (False, 20)


def test_lower_than_rules() -> None:
    assert r.evaluate(rule(op="lt", threshold=5.0), pts([9, 4]), NOW)[0] is True
    assert r.evaluate(rule(op="lte", threshold=4.0), pts([9, 4]), NOW)[0] is True
    assert r.evaluate(rule(op="lt", threshold=4.0), pts([9, 4]), NOW)[0] is False


def test_no_readings_means_not_violated() -> None:
    assert r.evaluate(rule(), [], NOW) == (False, None)


def test_hold_time_requires_the_condition_throughout() -> None:
    # 30 readings (15 minutes): hot only for the last 2 minutes.
    values = [60.0] * 26 + [90.0] * 4
    assert r.evaluate(rule(for_s=300, window_s=60), pts(values), NOW)[0] is False
    assert r.evaluate(rule(for_s=60, window_s=60), pts(values), NOW)[0] is True


def test_hold_time_met_when_always_over() -> None:
    assert r.evaluate(rule(for_s=600, window_s=60), pts([90.0] * 40), NOW)[0] is True


def test_a_gap_in_the_data_breaks_a_hold() -> None:
    values = pts([90.0] * 10)  # only the last 5 minutes exist
    assert r.evaluate(rule(for_s=900, window_s=60), values, NOW)[0] is False


def test_nan_readings_are_ignored() -> None:
    assert r.evaluate(rule(agg="max"), pts([float("nan"), 50.0]), NOW) == (False, 50.0)


def test_lookback_covers_window_and_hold() -> None:
    assert r.lookback_s(rule(window_s=300, for_s=600)) >= 900


def test_description_reads_like_a_sentence() -> None:
    text = r.describe(rule(agg="mean", for_s=120, threshold=80), "Temperature", "°C", 83.456)
    assert text == "Temperature: average over 5 min is 83.46 °C, above the limit of 80 °C for at least 2 min."
