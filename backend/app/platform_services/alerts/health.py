"""Sensor health checks. Pure functions: readings in, findings out. No database, no InfluxDB, no clock.

The checks look at the last three 5-minute windows (15 minutes) of readings, newest first, with `now` passed
in so every case can be tested with synthetic data.

    silent      a watched field sent nothing for 5 minutes
    stuck       the value did not change at all for 15 minutes
    impossible  out of its physical range, NaN, or pinned to an ADC rail, in every one of the 3 windows
    invalid     the firmware's own valid flag was false in every one of the 3 windows (and
                'uncalibrated' for the calibrated flag, where the sensor has one)
    abnormal    far from this sensor's own normal (robust z-score), the same way, in all 3 windows
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import fmean, median
from typing import Any

from .sensors import BY_KEY, NODE_OF, SENSORS, Sensor

WINDOW_S = 300
WINDOWS = 3
LOOKBACK_S = WINDOW_S * WINDOWS
SILENCE_S = 300
MIN_STUCK_POINTS = 20  # 15 minutes of 30-second readings is ~30, so this tolerates a few missed ones
MIN_STUCK_SPAN_S = 600
BAD_FRACTION = 0.5
Z_LIMIT = 4.0
BASELINE_MIN_SAMPLES = 576  # two days of 5-minute windows: no abnormal alerts before there is a baseline
# Keep the scale from collapsing when a signal is almost constant, or every wobble looks enormous.
REL_SCALE_FLOOR = 0.02

Series = list[tuple[datetime, float]]  # one field's readings, oldest first


@dataclass
class Finding:
    """A problem found now. `key` identifies it, so the same problem next minute updates one alert."""

    code: str
    severity: str
    title: str
    message: str
    sensor: str | None = None
    node: str | None = None
    value: float | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.code}:{self.sensor or self.node or ''}"


def _fmt(x: float) -> str:
    if x == 0:
        return "0"
    return f"{x:.3g}" if abs(x) < 1000 else f"{x:,.0f}"


def _windows(points: Series, now: datetime) -> list[Series]:
    """Readings split into WINDOWS windows of WINDOW_S seconds, newest window first."""
    out: list[Series] = [[] for _ in range(WINDOWS)]
    for t, v in points:
        age = (now - t).total_seconds()
        if 0 <= age < LOOKBACK_S:
            out[int(age // WINDOW_S)].append((t, v))
    return out


def is_impossible(sensor: Sensor, v: float) -> bool:
    return (
        not math.isfinite(v)
        or v < sensor.lo
        or v > sensor.hi
        or any(abs(v - r) < 1e-9 for r in sensor.rails)
    )


def robust_scale(median_: float, mad: float) -> float:
    return max(1.4826 * mad, REL_SCALE_FLOOR * abs(median_), 1e-6)


def compute_baseline(values: list[float]) -> tuple[float, float] | None:
    """(median, MAD) of a field's 5-minute averages, or None when there is too little history."""
    clean = [v for v in values if math.isfinite(v)]
    if len(clean) < BASELINE_MIN_SAMPLES:
        return None
    m = median(clean)
    return m, median(abs(v - m) for v in clean)


def _all_windows_bad(sensor: Sensor, windows: list[Series], is_bad) -> bool:
    for w in windows:
        if not w:
            return False
        if sum(1 for _, v in w if is_bad(v)) / len(w) < BAD_FRACTION:
            return False
    return True


def check_sensor(
    sensor: Sensor,
    data: dict[str, Series],
    now: datetime,
    baselines: dict[str, tuple[float, float]] | None = None,
) -> list[Finding]:
    """All problems with one sensor right now (empty = healthy)."""
    baselines = baselines or {}
    base: dict[str, Any] = {"sensor": sensor.key, "node": NODE_OF[sensor.measurement]}
    findings: list[Finding] = []

    # silent: the strongest problem, and it makes every other check meaningless
    silent = [
        f for f in sensor.fields
        if not any((now - t).total_seconds() < SILENCE_S for t, _ in data.get(f, []))
    ]  # fmt: skip
    if silent:
        names = ", ".join(silent)
        findings.append(
            Finding(
                "sensor_silent", "critical",
                f"{sensor.label} stopped sending data",
                f"No readings from the {sensor.label} sensor for at least {SILENCE_S // 60} minutes (missing: {names}).",
                detail={"fields": silent}, **base,
            )  # fmt: skip
        )
        return findings

    for f in sensor.fields:
        pts = data.get(f, [])
        recent = [(t, v) for t, v in pts if 0 <= (now - t).total_seconds() < LOOKBACK_S]
        windows = _windows(pts, now)

        # stuck
        if not sensor.counter and len(recent) >= MIN_STUCK_POINTS:
            span = (recent[-1][0] - recent[0][0]).total_seconds()
            values = [v for _, v in recent]
            if span >= MIN_STUCK_SPAN_S and max(values) == min(values) and math.isfinite(values[0]):
                findings.append(
                    Finding(
                        "sensor_stuck", "critical",
                        f"{sensor.label} reading is stuck",
                        f"{f} has not changed for {int(span / 60 + 0.5)} minutes (always {_fmt(values[0])} "
                        f"{sensor.unit}). A live sensor never stays this exactly constant.",
                        value=values[0], detail={"field": f}, **base,
                    )  # fmt: skip
                )

        # impossible
        if _all_windows_bad(sensor, windows, lambda v: is_impossible(sensor, v)):
            last = recent[-1][1] if recent else None
            shown = "not a number" if last is None or not math.isfinite(last) else f"{_fmt(last)} {sensor.unit}"
            findings.append(
                Finding(
                    "sensor_impossible", "warning",
                    f"{sensor.label} reading is impossible",
                    f"{f} reads {shown}, outside what this sensor can really measure "
                    f"({_fmt(sensor.lo)} to {_fmt(sensor.hi)} {sensor.unit}) or pinned at a dead-sensor value, "
                    "for the last 15 minutes.",
                    value=last if last is not None and math.isfinite(last) else None,
                    detail={"field": f}, **base,
                )  # fmt: skip
            )

        # abnormal (only for readings that are possible, and only once a baseline exists)
        bl = None if sensor.counter else baselines.get(f)
        if bl and all(windows) and not any(x.code == "sensor_impossible" for x in findings):
            med, mad = bl
            scale = robust_scale(med, mad)
            means = [fmean(v for _, v in w) for w in windows]
            zs = [(m - med) / scale for m in means]
            if all(abs(z) >= Z_LIMIT for z in zs) and (all(z > 0 for z in zs) or all(z < 0 for z in zs)):
                direction = "above" if zs[0] > 0 else "below"
                findings.append(
                    Finding(
                        "sensor_abnormal", "warning",
                        f"{sensor.label} is behaving abnormally",
                        f"{f} averages {_fmt(means[0])} {sensor.unit}, far {direction} its normal of "
                        f"{_fmt(med)} {sensor.unit} ({abs(zs[0]):.1f}x the usual spread) for 15 minutes. "
                        "This can be a faulty sensor or a real change in the pump.",
                        value=means[0], detail={"field": f, "z": round(zs[0], 2), "normal": med}, **base,
                    )  # fmt: skip
                )

    # invalid: the firmware's own flags
    for flag, code, what in (
        (sensor.valid_flag, "sensor_invalid", "reports its readings as invalid"),
        (sensor.calibrated_flag, "sensor_uncalibrated", "is not calibrated"),
    ):
        if not flag:
            continue
        windows = _windows(data.get(flag, []), now)
        if _all_windows_bad(sensor, windows, lambda v: v < 0.5):
            findings.append(
                Finding(
                    code, "warning",
                    f"{sensor.label} {what}",
                    f"The {sensor.label} sensor {what} ({flag} is false) for the last 15 minutes.",
                    detail={"flag": flag}, **base,
                )  # fmt: skip
            )
    return findings


def check_pump(
    data: dict[str, Series],
    now: datetime,
    baselines: dict[str, tuple[float, float]] | None = None,
) -> list[Finding]:
    """Health findings for the nine sensors of one pump.

    When every sensor of one ESP32 is silent the cause is the device (power, Wi-Fi, firmware), so that
    is ONE 'device offline' finding instead of one alert per sensor.
    """
    findings: list[Finding] = []
    for measurement, node in NODE_OF.items():
        mine = [s for s in SENSORS if s.measurement == measurement]
        per_sensor = {s.key: check_sensor(s, data, now, baselines) for s in mine}
        silent = [k for k, fs in per_sensor.items() if any(f.code == "sensor_silent" for f in fs)]
        if len(silent) == len(mine):
            names = ", ".join(BY_KEY[k].label for k in silent)
            findings.append(
                Finding(
                    "device_offline", "critical",
                    f"ESP32 {node.upper()} is offline",
                    f"All {len(mine)} sensors on {node.upper()} ({names}) stopped sending data. "
                    "Check the device's power and network.",
                    node=node,
                )
            )
        else:
            for fs in per_sensor.values():
                findings.extend(fs)
    return findings


def lookback_start(now: datetime) -> datetime:
    return now - timedelta(seconds=LOOKBACK_S + 60)
