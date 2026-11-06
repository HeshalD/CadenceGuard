"""Alert rules (stored and validated here) and raised alerts (listed, acknowledged, resolved here).

Every change is audited; none of it commits (the caller does). Deciding *when* to raise an alert is the
engine's job (engine.py).
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.models import Alert, AlertRule, Pump, User, WorkerHeartbeat
from app.shared.accounts import UserError, audit, utcnow

from .schemas import AlertOut, AlertSummary, EngineStatus

# What the dashboard already knows about every A1/A2 field (label, unit, family...).
_META_PATH = Path(__file__).resolve().parents[1] / "monitoring" / "features_meta.json"

RULE_FIELDS = (
    "name", "description", "pump_id", "kind", "measurement", "field", "agg", "window_s",
    "op", "threshold", "severity", "for_s", "cooldown_s", "is_enabled",
)  # fmt: skip


@lru_cache
def _known_fields() -> dict[str, dict[str, Any]]:
    return json.loads(_META_PATH.read_text(encoding="utf-8"))["fields"]


def field_info(measurement: str, field: str) -> tuple[str, str]:
    """(label, unit) for a field, falling back to the raw name for fields the dashboard has no metadata for."""
    meta = _known_fields().get(field)
    if meta is None or meta.get("measurement") != measurement:
        return field, ""
    return meta.get("label", field), meta.get("unit", "")


def check_field(measurement: str, field: str) -> None:
    """Reject a rule that can never work.

    A1 (`mech`) and A2 (`water`) fields are checked against the known list. `fused_features` fields come
    from B's pipeline, whose field set changes with its version, so only their format is checked.
    """
    if measurement in ("mech", "water"):
        meta = _known_fields().get(field)
        if meta is None or meta["measurement"] != measurement:
            raise UserError(f"'{field}' is not a known {measurement} field.", 422)
        if meta.get("unit") == "bool":
            raise UserError(f"'{field}' is a true/false flag; rules compare numbers.", 422)


def _check_pump(db: Session, pump_uuid: uuid.UUID | None) -> None:
    if pump_uuid is not None and db.get(Pump, pump_uuid) is None:
        raise UserError("No such pump. Register the pump first, or leave it empty for a rule on every pump.", 422)


def list_rules(db: Session, *, pump_uuid: uuid.UUID | None = None, include_global: bool = True) -> list[AlertRule]:
    """All rules, or those for one pump (plus the rules that apply to every pump unless told not to)."""
    # Most severe first (alphabetical order would put 'warning' before 'critical').
    severity_rank = case((AlertRule.severity == "critical", 0), (AlertRule.severity == "warning", 1), else_=2)
    stmt = select(AlertRule).order_by(severity_rank, AlertRule.name)
    if pump_uuid is not None:
        scope = AlertRule.pump_id == pump_uuid
        stmt = stmt.where(scope | AlertRule.pump_id.is_(None)) if include_global else stmt.where(scope)
    return list(db.scalars(stmt))


def create_rule(db: Session, *, data: dict[str, Any], actor: User, ip: str | None = None) -> AlertRule:
    name = data["name"].strip()
    if not name:
        raise UserError("Name is required.", 422)
    check_field(data["measurement"], data["field"])
    _check_pump(db, data.get("pump_id"))
    rule = AlertRule(created_by=actor.id, **{k: data[k] for k in RULE_FIELDS if k in data})
    rule.name = name
    db.add(rule)
    db.flush()
    audit(db, "alert_rule_created", actor_id=actor.id, subject=rule.name, ip=ip, detail=_summary(rule))
    return rule


def update_rule(
    db: Session, rule: AlertRule, *, changes: dict[str, Any], actor: User, ip: str | None = None
) -> AlertRule:
    """Apply only the fields that were sent. The combined result is validated, not just the new bits."""
    changes = {k: v for k, v in changes.items() if k in RULE_FIELDS}
    for required in ("name", "kind", "measurement", "field", "agg", "window_s", "op", "threshold",
                     "severity", "for_s", "cooldown_s", "is_enabled"):  # fmt: skip
        if required in changes and changes[required] is None:
            raise UserError(f"'{required}' cannot be empty.", 422)

    measurement = changes.get("measurement", rule.measurement)
    field = changes.get("field", rule.field)
    if "measurement" in changes or "field" in changes:
        check_field(measurement, field)
    if "pump_id" in changes:
        _check_pump(db, changes["pump_id"])

    changed = []
    for key, value in changes.items():
        if key == "name":
            value = value.strip()
            if not value:
                raise UserError("Name is required.", 422)
        if getattr(rule, key) != value:
            setattr(rule, key, value)
            changed.append(key)
    if changed:
        audit(
            db, "alert_rule_updated", actor_id=actor.id, subject=rule.name, ip=ip,
            detail=", ".join(changed),
        )  # fmt: skip
    return rule


def delete_rule(db: Session, rule: AlertRule, *, actor: User, ip: str | None = None) -> None:
    audit(db, "alert_rule_deleted", actor_id=actor.id, subject=rule.name, ip=ip, detail=_summary(rule))
    db.delete(rule)


def _summary(rule: AlertRule) -> str:
    return f"{rule.measurement}.{rule.field} {rule.agg}/{rule.window_s}s {rule.op} {rule.threshold} [{rule.severity}]"


# ---------------------------------------------------------------- raised alerts

ACTIVE = ("open", "acknowledged")
SEVERITY_RANK = case(
    (Alert.severity == "critical", 0), (Alert.severity == "warning", 1), else_=2
)
ENGINE_STALE_AFTER_S = 180


def to_out(db: Session, alert: Alert) -> AlertOut:
    pump = db.get(Pump, alert.pump_id) if alert.pump_id else None
    names: dict[Any, str] = {}
    for uid in (alert.acknowledged_by, alert.resolved_by):
        if uid and uid not in names:
            u = db.get(User, uid)
            names[uid] = (u.full_name or u.email) if u else "a removed user"
    return AlertOut(
        id=alert.id, pump_id=alert.pump_id, pump_code=pump.pump_id if pump else None,
        pump_name=pump.name if pump else None, rule_id=alert.rule_id, source=alert.source, code=alert.code,
        sensor=alert.sensor, severity=alert.severity, title=alert.title, message=alert.message,
        value=alert.value, status=alert.status, opened_at=alert.opened_at, last_seen_at=alert.last_seen_at,
        occurrences=alert.occurrences, acknowledged_at=alert.acknowledged_at,
        acknowledged_by=names.get(alert.acknowledged_by), resolved_at=alert.resolved_at,
        resolved_by=names.get(alert.resolved_by), resolved_reason=alert.resolved_reason,
    )  # fmt: skip


def list_alerts(
    db: Session, *, status: str | None, severity: str | None, pump_uuid: uuid.UUID | None, limit: int, offset: int
) -> list[Alert]:
    stmt = select(Alert)
    if status == "active":
        stmt = stmt.where(Alert.status.in_(ACTIVE))
    elif status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if pump_uuid:
        stmt = stmt.where(Alert.pump_id == pump_uuid)
    # Active first (most severe, newest), then history newest first.
    active_first = case((Alert.status.in_(ACTIVE), 0), else_=1)
    stmt = stmt.order_by(active_first, SEVERITY_RANK, Alert.opened_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))


def summary(db: Session) -> AlertSummary:
    counts = dict(
        db.execute(select(Alert.severity, func.count()).where(Alert.status.in_(ACTIVE)).group_by(Alert.severity)).all()
    )
    unack = db.scalar(select(func.count()).select_from(Alert).where(Alert.status == "open")) or 0
    c, w, i = counts.get("critical", 0), counts.get("warning", 0), counts.get("info", 0)
    return AlertSummary(critical=c, warning=w, info=i, total=c + w + i, unacknowledged=unack)


def engine_status(db: Session, now: datetime | None = None) -> EngineStatus:
    now = now or utcnow()
    hb = db.get(WorkerHeartbeat, "alerts")
    if hb is None:
        return EngineStatus(alive=False, last_beat_at=None, age_s=None, detail="The alert worker has not started yet.")
    beat = hb.beat_at if hb.beat_at.tzinfo else hb.beat_at.replace(tzinfo=timezone.utc)
    age = int((now - beat).total_seconds())
    return EngineStatus(alive=age <= ENGINE_STALE_AFTER_S, last_beat_at=beat, age_s=age, detail=hb.detail)


def acknowledge(db: Session, alert: Alert, *, actor: User, ip: str | None = None) -> Alert:
    if alert.status == "resolved":
        raise UserError("This alert is already resolved.", 409)
    if alert.status == "open":
        alert.status = "acknowledged"
        alert.acknowledged_by = actor.id
        alert.acknowledged_at = utcnow()
        audit(db, "alert_acknowledged", actor_id=actor.id, subject=alert.title, ip=ip)
    return alert


def resolve_manually(db: Session, alert: Alert, *, actor: User, ip: str | None = None) -> Alert:
    if alert.status == "resolved":
        raise UserError("This alert is already resolved.", 409)
    from .engine import resolve  # local import: engine imports this module

    resolve(db, alert, utcnow(), by=actor.id)
    audit(db, "alert_resolved", actor_id=actor.id, subject=alert.title, ip=ip)
    return alert


def pump_sensor_health(db: Session, pump: Pump):
    """One tile per sensor: its worst active alert decides the colour. Built from the alerts the engine keeps."""
    from .schemas import PumpSensorHealth, SensorHealth
    from .sensors import NODE_OF, SENSORS

    rank = {"critical": 3, "warning": 2, "info": 1}
    active = list(db.scalars(select(Alert).where(Alert.pump_id == pump.id, Alert.status.in_(ACTIVE))))
    outs = {a.id: to_out(db, a) for a in active}
    device = {a.detail.get("node"): a for a in active if a.code == "device_offline" and a.detail}
    tiles = []
    claimed: set[uuid.UUID] = set()
    for s in SENSORS:
        node = NODE_OF[s.measurement]
        mine = [a for a in active if a.sensor == s.key]
        if node in device:
            mine.append(device[node])
        claimed.update(a.id for a in mine)
        worst = max((rank[a.severity] for a in mine), default=0)
        status = {3: "critical", 2: "warning", 1: "info", 0: "ok"}[worst]
        mine.sort(key=lambda a: -rank[a.severity])
        tiles.append(
            SensorHealth(key=s.key, label=s.label, node=node, unit=s.unit, status=status,
                         alerts=[outs[a.id] for a in mine])  # fmt: skip
        )
    others = [outs[a.id] for a in active if a.id not in claimed]
    others.sort(key=lambda o: -rank[o.severity])
    return PumpSensorHealth(
        pump_id=pump.id, pump_code=pump.pump_id, pump_name=pump.name,
        engine=engine_status(db), sensors=tiles, other_alerts=others,
    )  # fmt: skip
