import math

import pytest

from app.platform_services.monitoring.derive import (
    auto_window,
    conductivity_from_tds,
    is_simulated,
    node_state,
    vibration_magnitude,
    window_label,
)


@pytest.mark.parametrize(
    "range_s,expected",
    [
        (15 * 60, 30),  # 15 min -> raw cadence
        (3600, 30),
        (6 * 3600, 60),
        (24 * 3600, 300),
        (7 * 86400, 1800),
        (15 * 86400, 3600),  # 15 days -> 1 h
    ],
)
def test_auto_window(range_s: int, expected: int) -> None:
    assert auto_window(range_s) == expected
    assert range_s / auto_window(range_s) <= 500


def test_auto_window_never_below_cadence() -> None:
    assert auto_window(60) == 30


def test_window_label() -> None:
    assert [window_label(s) for s in (30, 60, 300, 3600, 86400)] == ["30s", "1m", "5m", "1h", "1d"]


def test_vibration_magnitude() -> None:
    assert vibration_magnitude(3.0, 4.0, 0.0) == pytest.approx(5.0)
    assert vibration_magnitude(0.01, 0.02, 0.02) == pytest.approx(0.03)


@pytest.mark.parametrize("axes", [(None, 1.0, 1.0), (1.0, None, 1.0), (1.0, 1.0, math.nan), (True, 1.0, 1.0)])
def test_vibration_is_unavailable_not_zero_when_an_axis_is_missing(axes: tuple) -> None:
    assert vibration_magnitude(*axes) is None


def test_conductivity_from_tds() -> None:
    assert conductivity_from_tds(65.0) == pytest.approx(100.0)
    assert conductivity_from_tds(0.0) == 0.0  # a real zero stays zero
    assert conductivity_from_tds(None) is None  # missing stays missing
    assert conductivity_from_tds(math.inf) is None


@pytest.mark.parametrize(
    "age,state",
    [
        (0, "online"),
        (89.9, "online"),
        (90, "stale"),
        (599.9, "stale"),
        (600, "offline"),
        (86400, "offline"),
        (None, "offline"),
    ],
)
def test_node_state_thresholds(age: float | None, state: str) -> None:
    assert node_state(age) == state


@pytest.mark.parametrize(
    "pump,sim", [("demo", True), ("demo-2", True), ("DEMO_x", True), ("test", True), ("testing", False), ("pump1", False)]
)
def test_simulated_flag(pump: str, sim: bool) -> None:
    assert is_simulated(pump) is sim
