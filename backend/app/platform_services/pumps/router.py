"""Pump registry. Reading needs a signed-in user (see app/main.py); every change needs an admin."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Pump, User
from app.db.session import get_db
from app.platform_services.monitoring.influx import InfluxError
from app.platform_services.monitoring.router import _service as monitoring_service
from app.platform_services.users.router import current_admin
from app.shared.accounts import UserError

from . import service
from .schemas import DiscoveredPump, PumpCreate, PumpOut, PumpUpdate

router = APIRouter(tags=["pumps"])


def _ip(request: Request) -> str | None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    return ip[:45] if ip else None


def _out(pump: Pump, rule_count: int = 0) -> PumpOut:
    out = PumpOut.model_validate(pump)
    out.rule_count = rule_count
    return out


def _get_or_404(db: Session, pump_uuid: uuid.UUID) -> Pump:
    pump = service.get_pump(db, pump_uuid)
    if pump is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such pump.")
    return pump


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "pumps", "status": "ok"}


@router.get("", response_model=list[PumpOut])
def list_pumps(db: Session = Depends(get_db)) -> list[PumpOut]:
    return [_out(p, n) for p, n in service.with_rule_counts(db, service.list_pumps(db))]


@router.get("/discovered", response_model=list[DiscoveredPump])
def discovered(_: User = Depends(current_admin), db: Session = Depends(get_db)) -> list[DiscoveredPump]:
    """Pumps seen in InfluxDB that are not registered yet, so an admin can register them in one click."""
    try:
        seen = monitoring_service().pumps().pumps
    except InfluxError as e:
        # Same status and message the monitoring endpoints give (503 unreachable, 502 refused token...).
        raise HTTPException(e.status_code, e.message) from None
    registered = set(db.scalars(select(Pump.pump_id)))
    return [
        DiscoveredPump(
            pump_id=p.pump_id, site=p.site, nodes=p.nodes, last_seen=p.last_seen, is_simulated=p.is_simulated
        )
        for p in seen
        if p.pump_id not in registered
    ]


@router.get("/{pump_uuid}", response_model=PumpOut)
def get_pump(pump_uuid: uuid.UUID, db: Session = Depends(get_db)) -> PumpOut:
    pump = _get_or_404(db, pump_uuid)
    return _out(pump, service.with_rule_counts(db, [pump])[0][1])


@router.post("", response_model=PumpOut, status_code=status.HTTP_201_CREATED)
def create_pump(
    body: PumpCreate, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> PumpOut:
    try:
        pump = service.create_pump(
            db,
            pump_id=body.pump_id,
            name=body.name,
            site=body.site,
            description=body.description,
            actor=admin,
            ip=_ip(request),
        )
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(pump)
    return _out(pump)


@router.patch("/{pump_uuid}", response_model=PumpOut)
def update_pump(
    pump_uuid: uuid.UUID,
    body: PumpUpdate,
    request: Request,
    admin: User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> PumpOut:
    pump = _get_or_404(db, pump_uuid)
    try:
        service.update_pump(
            db, pump, actor=admin, fields=body.model_dump(exclude_unset=True), ip=_ip(request)
        )
    except UserError as e:
        db.rollback()
        raise HTTPException(e.status_code, e.message) from None
    db.commit()
    db.refresh(pump)
    return _out(pump, service.with_rule_counts(db, [pump])[0][1])


@router.delete("/{pump_uuid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pump(
    pump_uuid: uuid.UUID, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> Response:
    """Removes the pump and its own alert rules. To keep the history, deactivate it instead."""
    pump = _get_or_404(db, pump_uuid)
    service.delete_pump(db, pump, actor=admin, ip=_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
