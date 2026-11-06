"""Alert rules. Reading needs a signed-in user (see app/main.py); every change needs an admin."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.db.models import AlertRule, User
from app.db.session import get_db
from app.platform_services.users.router import current_admin
from app.shared.accounts import UserError

from . import service
from .schemas import RuleCreate, RuleOut, RuleUpdate

router = APIRouter(tags=["alerts"])


def _ip(request: Request) -> str | None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    return ip[:45] if ip else None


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
