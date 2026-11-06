"""Sign-in, token refresh and sign-out."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    new_refresh_token,
    verify_password,
)
from app.db.models import AuditLog, RefreshToken, User
from app.shared.accounts import audit, revoke_family, utcnow

# A rotated refresh token presented again within this window is treated as a race (two tabs refreshing
# at once), not theft. Later than this, the whole session family is revoked.
REFRESH_REUSE_GRACE = timedelta(seconds=30)


@dataclass(frozen=True)
class IssuedSession:
    access_token: str
    expires_in: int
    refresh_token: str


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail)


def recent_failures(db: Session, email: str) -> int:
    """Failed sign-ins for `email` in the throttle window, ignoring any before its last success."""
    settings = get_settings()
    since = utcnow() - timedelta(minutes=settings.login_window_minutes)
    last_ok = db.scalar(
        select(func.max(AuditLog.at)).where(AuditLog.action == "login_ok", AuditLog.subject == email)
    )
    if last_ok is not None and last_ok > since:
        since = last_ok
    return (
        db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "login_failed", AuditLog.subject == email, AuditLog.at > since)
        )
        or 0
    )


def authenticate(db: Session, email: str, password: str) -> User | None:
    """The active user with this email and password, or None. Takes the same time either way."""
    user = db.scalar(select(User).where(User.email == email))
    matched = verify_password(user.password_hash if user else None, password)
    if user is None or not matched or not user.is_active:
        return None
    if needs_rehash(user.password_hash):  # parameters were strengthened since this hash was made
        user.password_hash = hash_password(password)
    return user


def issue_session(
    db: Session, user: User, user_agent: str | None, family_id: uuid.UUID | None = None
) -> IssuedSession:
    """Mint an access token and a new refresh token (new family unless `family_id` is given)."""
    raw = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=hash_refresh_token(raw),
            expires_at=utcnow() + timedelta(days=get_settings().refresh_token_ttl_days),
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    access, ttl = create_access_token(user.id, user.role)
    return IssuedSession(access_token=access, expires_in=ttl, refresh_token=raw)


def rotate(db: Session, raw_token: str, user_agent: str | None, ip: str | None) -> tuple[User, IssuedSession]:
    """Exchange a refresh token for a new session, or raise 401. Commits on every path it changes data."""
    row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update()  # two simultaneous refreshes of one token are handled one after the other
    )
    if row is None or row.revoked_at is not None or row.expires_at <= utcnow():
        raise _unauthorized("Session expired. Sign in again.")

    if row.used_at is not None and utcnow() - row.used_at > REFRESH_REUSE_GRACE:
        revoke_family(db, row.family_id)
        audit(db, "refresh_reuse_detected", actor_id=row.user_id, ip=ip, detail="rotated token presented again")
        db.commit()
        raise _unauthorized("Session expired. Sign in again.")

    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        revoke_family(db, row.family_id)
        db.commit()
        raise _unauthorized("Session expired. Sign in again.")

    if row.used_at is None:
        row.used_at = utcnow()
    session = issue_session(db, user, user_agent, family_id=row.family_id)
    db.commit()
    return user, session


def end_session(db: Session, raw_token: str | None) -> None:
    """Revoke the session family of this refresh token (no error if it is unknown)."""
    if not raw_token:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    if row is not None:
        revoke_family(db, row.family_id)
        db.commit()
