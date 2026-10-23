"""Pure rules shared by the endpoints: windows, derived values, node states."""

import math
from typing import Literal

CADENCE_S = 30  # one telemetry message per node every 30 s
EXPECTED_PER_10_MIN = 600 // CADENCE_S
ONLINE_BELOW_S = 90
STALE_BELOW_S = 600
GAP_THRESHOLD_S = 75  # > 2.5 cadences between messages means at least one was lost

TDS_PER_CONDUCTIVITY = 0.65  # TDS (ppm) = EC (uS/cm) x 0.65

# Aggregation steps to choose from; the smallest is the telemetry cadence.
NICE_STEPS_S = [30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10_800, 21_600, 43_200, 86_400]
MAX_POINTS = 500

NodeState = Literal["online", "stale", "offline"]


def auto_window(range_seconds: float, max_points: int = MAX_POINTS) -> int:
    """Smallest nice step that keeps a series at or under `max_points` points."""
    target = range_seconds / max_points
    for step in NICE_STEPS_S:
        if step >= target:
            return step
    return NICE_STEPS_S[-1]


def nice_step_at_least(seconds: float, minimum: int = 60) -> int:
    for step in NICE_STEPS_S:
        if step >= max(seconds, minimum):
            return step
    return NICE_STEPS_S[-1]


def window_label(seconds: int) -> str:
    for unit, size in (("d", 86_400), ("h", 3600), ("m", 60)):
        if seconds % size == 0:
            return f"{seconds // size}{unit}"
    return f"{seconds}s"


def _finite(v: object) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def vibration_magnitude(x_std: object, y_std: object, z_std: object) -> float | None:
    """sqrt(std_x^2 + std_y^2 + std_z^2) in g. Unavailable if any axis is missing."""
    x, y, z = (_finite(v) for v in (x_std, y_std, z_std))
    if x is None or y is None or z is None:
        return None
    return math.sqrt(x * x + y * y + z * z)


def conductivity_from_tds(tds_ppm: object) -> float | None:
    """Electrical conductivity in uS/cm, derived from calibrated TDS."""
    tds = _finite(tds_ppm)
    return None if tds is None else tds / TDS_PER_CONDUCTIVITY


def node_state(age_s: float | None) -> NodeState:
    if age_s is None:
        return "offline"
    if age_s < ONLINE_BELOW_S:
        return "online"
    if age_s < STALE_BELOW_S:
        return "stale"
    return "offline"


def is_simulated(pump_id: str) -> bool:
    """Placeholder / simulated pumps: ids starting with "demo" or equal to "test"."""
    p = pump_id.lower()
    return p.startswith("demo") or p == "test"
