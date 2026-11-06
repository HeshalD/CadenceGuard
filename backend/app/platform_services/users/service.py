"""User administration. Every change is audited; none of it commits (the caller does)."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import ROLE_RANK, hash_password, password_problems
from app.db.models import User
from app.shared.accounts import UserError, audit, normalize_email, revoke_all_sessions, set_password


def _validate_role(role: str) -> None:
    if role not in ROLE_RANK:
        raise UserError(f"Unknown role {role!r}. Use one of: {', '.join(ROLE_RANK)}.", 422)


def _other_active_admins(db: Session, excluding: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == "admin", User.is_active.is_(True), User.id != excluding)
        )
        or 0
    )


def create_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: str = "viewer",
    actor_id: uuid.UUID | None = None,
    ip: str | None = None,
) -> User:
    email = normalize_email(email)
    full_name = full_name.strip()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise UserError("Not a valid email address.", 422)
    if not full_name:
        raise UserError("Name is required.", 422)
    _validate_role(role)
    problems = password_problems(password, email)
    if problems:
        raise UserError("Password " + "; ".join(problems) + ".", 422)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise UserError("A user with that email already exists.", 409)

    user = User(email=email, full_name=full_name, password_hash=hash_password(password), role=role)
    db.add(user)
    db.flush()  # assigns the id for the audit row
    audit(db, "user_created", actor_id=actor_id, subject=email, ip=ip, detail=f"role={role}")
    return user


def update_user(
    db: Session,
    user: User,
    *,
    actor: User,
    full_name: str | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    ip: str | None = None,
) -> User:
    changes: list[str] = []
    if full_name is not None and full_name.strip() != user.full_name:
        if not full_name.strip():
            raise UserError("Name is required.", 422)
        user.full_name = full_name.strip()
        changes.append("name")

    role_changing = role is not None and role != user.role
    deactivating = is_active is False and user.is_active
    if role is not None:
        _validate_role(role)
    if user.id == actor.id and (role_changing or deactivating):
        raise UserError("You cannot change your own role or deactivate yourself.", 409)
    # Never leave the system without an administrator who can sign in.
    loses_admin = user.role == "admin" and user.is_active and (
        (role_changing and role != "admin") or deactivating
    )
    if loses_admin and _other_active_admins(db, user.id) == 0:
        raise UserError("This is the last active administrator.", 409)

    if role_changing:
        user.role = role  # type: ignore[assignment]
        changes.append(f"role={role}")
    if is_active is not None and is_active != user.is_active:
        user.is_active = is_active
        changes.append("activated" if is_active else "deactivated")
    if deactivating or role_changing:
        revoke_all_sessions(db, user.id)  # they sign in again and pick up the new access level
    if changes:
        audit(db, "user_updated", actor_id=actor.id, subject=user.email, ip=ip, detail=", ".join(changes))
    return user


def admin_set_password(db: Session, user: User, new_password: str, *, actor: User, ip: str | None = None) -> None:
    set_password(db, user, new_password)
    audit(db, "password_reset_by_admin", actor_id=actor.id, subject=user.email, ip=ip)
