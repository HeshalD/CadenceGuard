"""Alert rule management. Every change is audited; none of it commits (the caller does).

Rules are only stored and validated here. Evaluating them and raising alerts is roadmap R3.
"""

from __future__ import annotations

import json
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.db.models import AlertRule, Pump, User
from app.shared.accounts import UserError, audit

# What the dashboard already knows about every A1/A2 field (label, unit, family...).
_META_PATH = Path(__file__).resolve().parents[1] / "monitoring" / "features_meta.json"

RULE_FIELDS = (
    "name", "description", "pump_id", "kind", "measurement", "field", "agg", "window_s",
    "op", "threshold", "severity", "for_s", "cooldown_s", "is_enabled",
)  # fmt: skip


@lru_cache
def _known_fields() -> dict[str, dict[str, Any]]:
    return json.loads(_META_PATH.read_text(encoding="utf-8"))["fields"]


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
