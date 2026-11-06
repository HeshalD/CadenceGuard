"""Admin-only user management. The whole router requires the admin role (see app/main.py); each
endpoint also re-reads the caller from the database so a demoted admin loses access immediately."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, require_role
from app.db.models import User
from app.db.session import get_db
from app.platform_services.auth.schemas import UserOut
from app.shared.accounts import UserError, audit, revoke_all_sessions

from . import service
from .schemas import PasswordSet, UserCreate, UserUpdate

router = APIRouter(tags=["users"])


def current_admin(auth: AuthUser = Depends(require_role("admin")), db: Session = Depends(get_db)) -> User:
    row = db.get(User, auth.id)
    if row is None or not row.is_active or row.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
    return row


def _ip(request: Request) -> str | None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    return ip[:45] if ip else None


def _get_or_404(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such user.")
    return user


def _as_http(e: UserError) -> HTTPException:
    return HTTPException(e.status_code, e.message)


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "users", "status": "ok"}


@router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(current_admin), db: Session = Depends(get_db)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.created_at)))


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: UserCreate, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> User:
    try:
        user = service.create_user(
            db,
            email=body.email,
            full_name=body.full_name,
            password=body.password,
            role=body.role,
            actor_id=admin.id,
            ip=_ip(request),
        )
    except UserError as e:
        db.rollback()
        raise _as_http(e) from None
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    admin: User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> User:
    user = _get_or_404(db, user_id)
    try:
        service.update_user(
            db, user, actor=admin, full_name=body.full_name, role=body.role, is_active=body.is_active, ip=_ip(request)
        )
    except UserError as e:
        db.rollback()
        raise _as_http(e) from None
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: uuid.UUID,
    body: PasswordSet,
    request: Request,
    admin: User = Depends(current_admin),
    db: Session = Depends(get_db),
) -> Response:
    user = _get_or_404(db, user_id)
    try:
        service.admin_set_password(db, user, body.new_password, actor=admin, ip=_ip(request))
    except UserError as e:
        db.rollback()
        raise _as_http(e) from None
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{user_id}/revoke-sessions", status_code=status.HTTP_204_NO_CONTENT)
def revoke_sessions(
    user_id: uuid.UUID, request: Request, admin: User = Depends(current_admin), db: Session = Depends(get_db)
) -> Response:
    """Sign a user out of every browser and phone (a lost phone, a leaver). Their access tokens still work
    for up to 15 minutes; they cannot be renewed."""
    user = _get_or_404(db, user_id)
    revoke_all_sessions(db, user.id)
    audit(db, "sessions_revoked_by_admin", actor_id=admin.id, subject=user.email, ip=_ip(request))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
