"""Account operations shared by the auth module, the users module and the command-line tool."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.security import hash_password, password_problems
from app.db.models import AuditLog, RefreshToken, User


class UserError(Exception):
    """A rule was broken (bad input, duplicate email, last admin...). `status_code` suits an HTTP reply."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def audit(
    db: Session,
    action: str,
    *,
    actor_id: uuid.UUID | None = None,
    subject: str | None = None,
    ip: str | None = None,
    detail: str | None = None,
) -> None:
    """Queue an audit row; it is saved with the caller's commit."""
    db.add(AuditLog(action=action, actor_id=actor_id, subject=subject, ip=ip, detail=detail))


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def revoke_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    """Sign the user out everywhere (their access tokens still expire within minutes)."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def set_password(db: Session, user: User, new_password: str) -> None:
    """Validate, hash and store a new password, and end all of the user's sessions."""
    problems = password_problems(new_password, user.email)
    if problems:
        raise UserError("Password " + "; ".join(problems) + ".", 422)
    user.password_hash = hash_password(new_password)
    revoke_all_sessions(db, user.id)
