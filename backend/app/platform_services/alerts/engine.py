"""The alert engine: one `run_cycle` looks at every active pump, turns sensor-health problems and rule
violations into alerts, and resolves alerts whose problem has gone away.

Everything about *what is wrong* lives in health.py / rules_eval.py (pure). This module is the glue: it reads
data through a `DataSource`, keeps one open alert per problem, and queues notifications. It never commits;
the caller (the worker, or a test) does, so one cycle is one transaction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Alert, AlertRule, Pump, SensorBaseline
from app.platform_services.monitoring.influx import InfluxError
from app.shared.accounts import utcnow

from app.platform_services.notifications import service as notify

from . import health, rules_eval
from .health import Finding
from .sensors import SENSORS, fields_of
from .service import field_info
from .source import DataSource

log = logging.getLogger(__name__)

RESOLVE_AFTER_CLEAN_CYCLES = 3
SENSOR_COOLDOWN_S = 900
SYSTEM_KEY = "system:data_source"


@dataclass
class CycleResult:
    pumps: int = 0
    opened: int = 0
    updated: int = 0
    resolved: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class _Wanted:
    """A problem that exists right now, ready to become (or update) an alert."""

    key: str
    source: str
    code: str
    severity: str
    title: str
    message: str
    sensor: str | None = None
    rule_id: Any = None
    value: float | None = None
    detail: dict[str, Any] | None = None
    cooldown_s: int = SENSOR_COOLDOWN_S


def _pump_key(pump: Pump, finding: Finding) -> str:
    return f"pump:{pump.id}:{finding.key}"


def _from_finding(pump: Pump, f: Finding) -> _Wanted:
    where = f" on {pump.name}"
    return _Wanted(
        key=_pump_key(pump, f),
        source="sensor",
        code=f.code,
        severity=f.severity,
        title=f"{f.title}{where}",
        message=f.message,
        sensor=f.sensor,
        value=f.value,
        detail={**f.detail, "node": f.node},
    )


# ---------------------------------------------------------------- reading the data


def _sensor_findings(
    db: Session, source: DataSource, pump: Pump, now: datetime
) -> list[Finding]:
    since = health.lookback_start(now)
    data: dict[str, health.Series] = {}
    for measurement in ("mech", "water"):
        data.update(source.recent(pump.pump_id, measurement, fields_of(measurement), since))
    baselines = {
        b.field: (b.median, b.mad)
        for b in db.scalars(select(SensorBaseline).where(SensorBaseline.pump_id == pump.id))
    }
    findings = health.check_pump(data, now, baselines)
    # The "silent" message is much more useful with a last-seen time.
    for f in findings:
        if f.code in ("sensor_silent", "device_offline"):
            _add_last_seen(source, pump, f)
    return findings


def _add_last_seen(source: DataSource, pump: Pump, f: Finding) -> None:
    measurement = "mech" if (f.node or "") == "a1" else "water"
    if f.sensor:
        sensor = next(s for s in SENSORS if s.key == f.sensor)
        measurement, flds = sensor.measurement, list(sensor.fields)
    else:
        flds = [x for x in fields_of(measurement)]
    try:
        seen = source.last_seen(pump.pump_id, measurement, flds)
    except InfluxError:
        return
    if seen is None:
        f.message += " No reading has been received in the last 30 days."
    else:
        f.message += f" Last reading: {seen.strftime('%Y-%m-%d %H:%M')} UTC."
        f.detail["last_seen"] = seen.isoformat()


def _rule_findings(
    db: Session, source: DataSource, pump: Pump, now: datetime
) -> list[_Wanted]:
    rules = list(
        db.scalars(
            select(AlertRule).where(
                AlertRule.is_enabled.is_(True),
                (AlertRule.pump_id == pump.id) | AlertRule.pump_id.is_(None),
            )
        )
    )
    if not rules:
        return []
    # One query per (measurement, field), long enough for every rule that uses it.
    need: dict[tuple[str, str], int] = {}
    for r in rules:
        k = (r.measurement, r.field)
        need[k] = max(need.get(k, 0), rules_eval.lookback_s(r))
    series: dict[tuple[str, str], health.Series] = {}
    for (measurement, fld), secs in need.items():
        got = source.recent(pump.pump_id, measurement, [fld], now - timedelta(seconds=secs))
        series[(measurement, fld)] = got.get(fld, [])
    out: list[_Wanted] = []
    for r in rules:
        violated, value = rules_eval.evaluate(r, series[(r.measurement, r.field)], now)
        if not violated:
            continue
        label, unit = field_info(r.measurement, r.field)
        out.append(
            _Wanted(
                key=f"pump:{pump.id}:rule:{r.id}",
                source="rule",
                code="rule",
                severity=r.severity,
                title=f"{r.name} on {pump.name}",
                message=rules_eval.describe(r, label, unit, value),
                rule_id=r.id,
                value=value,
                detail={"field": r.field, "measurement": r.measurement, "kind": r.kind},
                cooldown_s=r.cooldown_s,
            )
        )
    return out


# ---------------------------------------------------------------- keeping alerts in step


def _open_alerts(db: Session, pump_id: Any) -> dict[str, Alert]:
    stmt = select(Alert).where(Alert.status != "resolved")
    stmt = stmt.where(Alert.pump_id.is_(None) if pump_id is None else Alert.pump_id == pump_id)
    return {a.dedupe_key: a for a in db.scalars(stmt)}


def _recently_notified(db: Session, key: str, cooldown_s: int, now: datetime) -> bool:
    """Was an alert with this key opened within its cooldown? Repeats then reach the in-app list only."""
    if cooldown_s <= 0:
        return False
    cutoff = now - timedelta(seconds=cooldown_s)
    return (
        db.scalar(select(Alert.id).where(Alert.dedupe_key == key, Alert.opened_at > cutoff).limit(1))
        is not None
    )


def _reconcile(
    db: Session,
    pump: Pump | None,
    wanted: list[_Wanted],
    now: datetime,
    result: CycleResult,
) -> None:
    existing = _open_alerts(db, pump.id if pump else None)
    seen: set[str] = set()
    for w in wanted:
        if w.key in seen:  # e.g. two axes stuck at once: one alert is enough
            continue
        seen.add(w.key)
        alert = existing.get(w.key)
        if alert is not None:
            alert.last_seen_at = now
            alert.occurrences += 1
            alert.healthy_streak = 0
            alert.message, alert.value, alert.detail = w.message, w.value, w.detail
            if w.severity != alert.severity:  # e.g. a warning that has become critical
                alert.severity = w.severity
            result.updated += 1
            continue
        quiet = _recently_notified(db, w.key, w.cooldown_s, now)
        alert = Alert(
            pump_id=pump.id if pump else None,
            rule_id=w.rule_id,
            source=w.source,
            code=w.code,
            sensor=w.sensor,
            dedupe_key=w.key,
            severity=w.severity,
            title=w.title,
            message=w.message,
            value=w.value,
            detail=w.detail,
            status="open",
            opened_at=now,
            last_seen_at=now,
        )
        db.add(alert)
        db.flush()
        notify.queue(db, alert, "opened", now, quiet=quiet)
        result.opened += 1

    for key, alert in existing.items():
        if key in seen:
            continue
        alert.healthy_streak += 1
        if alert.healthy_streak >= RESOLVE_AFTER_CLEAN_CYCLES:
            resolve(db, alert, now, by=None)
            result.resolved += 1


def resolve(db: Session, alert: Alert, now: datetime, by: Any) -> None:
    """Close an alert (automatically when `by` is None, otherwise a person) and tell those who were told."""
    alert.status = "resolved"
    alert.resolved_at = now
    alert.resolved_by = by
    alert.resolved_reason = "manual" if by else "auto"
    db.flush()
    notify.queue(db, alert, "resolved", now)


# ---------------------------------------------------------------- one cycle


def run_cycle(db: Session, source: DataSource, now: datetime | None = None) -> CycleResult:
    now = now or utcnow()
    result = CycleResult()
    pumps = list(db.scalars(select(Pump).where(Pump.is_active.is_(True)).order_by(Pump.pump_id)))
    result.pumps = len(pumps)
    unreachable: str | None = None

    # Alerts left open on a pump that has since been deactivated clear themselves.
    for gone in db.scalars(select(Pump).where(Pump.is_active.is_(False))):
        _reconcile(db, gone, [], now, result)

    for pump in pumps:
        try:
            wanted = [_from_finding(pump, f) for f in _sensor_findings(db, source, pump, now)]
            wanted += _rule_findings(db, source, pump, now)
        except InfluxError as e:
            # Do not touch this pump's alerts: not being able to look is not the same as everything being fine
            # (or broken), and it must not flood alerts for every sensor.
            unreachable = e.message
            result.errors.append(f"{pump.pump_id}: {e.message}")
            continue
        _reconcile(db, pump, wanted, now, result)

    # A single system alert tells people the engine is blind; it clears when data can be read again.
    system: list[_Wanted] = []
    if unreachable and pumps:
        system.append(
            _Wanted(
                key=SYSTEM_KEY, source="system", code="data_source", severity="critical",
                title="Alert engine cannot read sensor data",
                message=f"{unreachable} Sensor and rule alerts are paused until this is fixed.",
                cooldown_s=SENSOR_COOLDOWN_S,
            )  # fmt: skip
        )
    _reconcile(db, None, system, now, result)
    return result
