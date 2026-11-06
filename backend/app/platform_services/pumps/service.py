"""Pump registry. Every change is audited; none of it commits (the caller does)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AlertRule, Pump, User
from app.shared.accounts import UserError, audit


def with_rule_counts(db: Session, pumps: list[Pump]) -> list[tuple[Pump, int]]:
    """Pair each pump with the number of rules that are specific to it (not counting global rules)."""
    if not pumps:
        return []
    counts = dict(
        db.execute(
            select(AlertRule.pump_id, func.count())
            .where(AlertRule.pump_id.in_([p.id for p in pumps]))
            .group_by(AlertRule.pump_id)
        ).all()
    )
    return [(p, counts.get(p.id, 0)) for p in pumps]


def list_pumps(db: Session) -> list[Pump]:
    # Active pumps first, then by name.
    return list(db.scalars(select(Pump).order_by(Pump.is_active.desc(), func.lower(Pump.name))))


def create_pump(
    db: Session,
    *,
    pump_id: str,
    name: str,
    site: str | None,
    description: str | None,
    actor: User,
    ip: str | None = None,
) -> Pump:
    name = name.strip()
    if not name:
        raise UserError("Name is required.", 422)
    if db.scalar(select(Pump.id).where(Pump.pump_id == pump_id)) is not None:
        raise UserError(f"A pump with pump_id '{pump_id}' is already registered.", 409)
    pump = Pump(pump_id=pump_id, name=name, site=site, description=description)
    db.add(pump)
    db.flush()
    audit(db, "pump_created", actor_id=actor.id, subject=pump_id, ip=ip, detail=f"name={pump.name}")
    return pump


def update_pump(
    db: Session,
    pump: Pump,
    *,
    actor: User,
    fields: dict[str, object],
    ip: str | None = None,
) -> Pump:
    """Apply the fields that were actually sent (a field sent as null clears site/description)."""
    changed: list[str] = []
    for key, value in fields.items():
        if key == "name":
            if value is None or not str(value).strip():
                raise UserError("Name is required.", 422)
            value = str(value).strip()
        if key == "is_active" and value is None:
            continue
        if getattr(pump, key) != value:
            setattr(pump, key, value)
            changed.append(key)
    if changed:
        audit(db, "pump_updated", actor_id=actor.id, subject=pump.pump_id, ip=ip, detail=", ".join(changed))
    return pump


def delete_pump(db: Session, pump: Pump, *, actor: User, ip: str | None = None) -> int:
    """Delete the pump and (by cascade) its own rules. Returns how many rules went with it."""
    rules = db.scalar(select(func.count()).select_from(AlertRule).where(AlertRule.pump_id == pump.id)) or 0
    audit(db, "pump_deleted", actor_id=actor.id, subject=pump.pump_id, ip=ip, detail=f"rules_deleted={rules}")
    db.delete(pump)
    return rules


def get_pump(db: Session, pump_uuid: uuid.UUID) -> Pump | None:
    return db.get(Pump, pump_uuid)
