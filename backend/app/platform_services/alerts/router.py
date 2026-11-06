"""Alert rules and raised alerts.

Reading needs a signed-in user (see app/main.py). Changing rules needs an admin; acknowledging and
resolving alerts needs an operator or an admin.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, require_role
from app.db.models import Alert, AlertRule, Pump, User
from app.db.session import get_db
from app.platform_services.users.router import current_admin
from app.shared.accounts import UserError

from . import service
from .schemas import AlertOut, AlertSummary, PumpSensorHealth, RuleCreate, RuleOut, RuleUpdate

router = APIRouter(tags=["alerts"])


def _ip(request: Request) -> str | None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    return ip[:45] if ip else None


def current_operator(
    auth: AuthUser = Depends(require_role("operator")), db: Session = Depends(get_db)
) -> User:
    row = db.get(User, auth.id)
    if row is None or not row.is_active or row.role not in ("operator", "admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
    return row


def _alert_or_404(db: Session, alert_id: uuid.UUID) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such alert.")
    return alert


def _get_or_404(db: Session, rule_id: uuid.UUID) -> AlertRule:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such alert rule.")
    return rule


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "alerts", "status": "ok"}


@router.get("/rules", response_model=list[RuleOut])
def list_rules(
    pump_id: uuid.UUID | None = Query(default=None, description="Only rules for this pump (its `id`)"),
    include_global: bool = Query(default=True, description="With pump_id: also the rules for every pump"),
    db: Session = Depends(get_db),
) -> list[AlertRule]:
    return service.list_rules(db, pump_uuid=pump_id, include_global=include_global)


@router.get("/rules/{rule_id}", response_model=RuleOut)
def get_rule(rule_id: uuid.UUID, db: Session = Depends(get_db)) -> AlertRule:
    return _get_or_404(db, rule_id)


@router.post("/rules", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(
    body: RuleCreate, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> AlertRule:
    try:
        rule = service.create_rule(db, data=body.model_dump(), actor=admin, ip=_ip(request))
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/rules/{rule_id}", response_model=RuleOut)
def update_rule(
    rule_id: uuid.UUID,
    body: RuleUpdate,
    request: Request,
    admin: User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> AlertRule:
    rule = _get_or_404(db, rule_id)
    try:
        service.update_rule(db, rule, changes=body.model_dump(exclude_unset=True), actor=admin, ip=_ip(request))
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    rule_id: uuid.UUID, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> Response:
    rule = _get_or_404(db, rule_id)
    service.delete_rule(db, rule, actor=admin, ip=_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- raised alerts


@router.get("", response_model=list[AlertOut])
def list_alerts(
    status_: str | None = Query(default="active", alias="status", pattern="^(active|open|acknowledged|resolved|all)$"),
    severity: str | None = Query(default=None, pattern="^(info|warning|critical)$"),
    pump_id: uuid.UUID | None = Query(default=None, description="A pump's `id`"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    rows = service.list_alerts(
        db, status=None if status_ == "all" else status_, severity=severity, pump_uuid=pump_id,
        limit=limit, offset=offset,
    )  # fmt: skip
    return [service.to_out(db, a) for a in rows]


@router.get("/summary", response_model=AlertSummary)
def alert_summary(db: Session = Depends(get_db)) -> AlertSummary:
    return service.summary(db)


@router.get("/pumps/{pump_uuid}/sensors", response_model=PumpSensorHealth)
def pump_sensors(pump_uuid: uuid.UUID, db: Session = Depends(get_db)) -> PumpSensorHealth:
    pump = db.get(Pump, pump_uuid)
    if pump is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such pump.")
    return service.pump_sensor_health(db, pump)


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: uuid.UUID, db: Session = Depends(get_db)) -> AlertOut:
    return service.to_out(db, _alert_or_404(db, alert_id))


@router.post("/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(
    alert_id: uuid.UUID, request: Request, user: User = Depends(current_operator), db: Session = Depends(get_db)
) -> AlertOut:
    alert = _alert_or_404(db, alert_id)
    try:
        service.acknowledge(db, alert, actor=user, ip=_ip(request))
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(alert)
    return service.to_out(db, alert)


@router.post("/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert(
    alert_id: uuid.UUID, request: Request, user: User = Depends(current_operator), db: Session = Depends(get_db)
) -> AlertOut:
    """Close an alert by hand. If the problem is still there the engine raises a fresh alert on its next
    check; use acknowledge to say 'I am on it' without that."""
    alert = _alert_or_404(db, alert_id)
    try:
        service.resolve_manually(db, alert, actor=user, ip=_ip(request))
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(alert)
    return service.to_out(db, alert)
