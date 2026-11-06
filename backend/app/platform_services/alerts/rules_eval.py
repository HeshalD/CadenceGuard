"""Evaluating a stored alert rule against readings. Pure: no database, no InfluxDB, no clock.

A rule says: take `agg` of `field` over the last `window_s` seconds, compare with `threshold`, and require
that to have been true for `for_s` seconds. "Have been true for" is checked by re-evaluating the aggregate
at evenly spaced moments across that period; every one of them has to violate the threshold.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from statistics import fmean
from typing import Any, Protocol

Series = list[tuple[datetime, float]]  # oldest first

MAX_CHECKPOINTS = 30
READING_INTERVAL_S = 30  # how often a field is written; sets how finely a hold period is sampled

OPS = {
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
}
OP_WORDS = {"gt": "above", "gte": "at or above", "lt": "below", "lte": "at or below"}
AGG_WORDS = {"last": "latest value", "mean": "average", "min": "lowest value", "max": "highest value"}


class RuleLike(Protocol):
    agg: str
    window_s: int
    op: str
    threshold: float
    for_s: int


def lookback_s(rule: RuleLike) -> int:
    """How much history is needed to judge the rule."""
    return rule.window_s + rule.for_s + READING_INTERVAL_S


def aggregate(points: Series, agg: str, end: datetime, window_s: int) -> float | None:
    """`agg` over the readings in (end - window_s, end]; None when there are none."""
    start = end - timedelta(seconds=window_s)
    vals = [v for t, v in points if start < t <= end and math.isfinite(v)]
    if not vals:
        return None
    if agg == "last":
        return vals[-1]
    if agg == "mean":
        return fmean(vals)
    if agg == "min":
        return min(vals)
    if agg == "max":
        return max(vals)
    raise ValueError(f"unknown aggregation {agg!r}")


def checkpoints(now: datetime, for_s: int) -> list[datetime]:
    if for_s <= 0:
        return [now]
    n = max(2, min(MAX_CHECKPOINTS, for_s // READING_INTERVAL_S + 1))
    return [now - timedelta(seconds=for_s * i / (n - 1)) for i in range(n)]


def evaluate(rule: RuleLike, points: Series, now: datetime) -> tuple[bool, float | None]:
    """(violated, current value). A moment with no readings counts as not violating: a missing signal is the
    sensor-health checks' business, not a threshold breach."""
    current = aggregate(points, rule.agg, now, rule.window_s)
    compare = OPS[rule.op]
    for moment in checkpoints(now, rule.for_s):
        v = aggregate(points, rule.agg, moment, rule.window_s)
        if v is None or not compare(v, rule.threshold):
            return False, current
    return True, current


def describe(rule: Any, field_label: str, unit: str, value: float | None) -> str:
    unit_s = f" {unit}" if unit and unit != "bool" else ""
    what = AGG_WORDS[rule.agg]
    over = "" if rule.agg == "last" else f" over {_dur(rule.window_s)}"
    shown = "unknown" if value is None else f"{value:.4g}{unit_s}"
    hold = f" for at least {_dur(rule.for_s)}" if rule.for_s else ""
    return (
        f"{field_label}: {what}{over} is {shown}, {OP_WORDS[rule.op]} the limit of "
        f"{rule.threshold:g}{unit_s}{hold}."
    )


def _dur(s: int) -> str:
    if s >= 3600 and s % 3600 == 0:
        return f"{s // 3600} h"
    if s >= 60 and s % 60 == 0:
        return f"{s // 60} min"
    return f"{s} s"
