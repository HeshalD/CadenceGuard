"""Sign-in, token refresh and sign-out."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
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
# Phones lose signal mid-refresh and retry minutes later with the token whose answer never arrived, so
# they get a longer window before a repeat counts as theft.
MOBILE_REFRESH_REUSE_GRACE = timedelta(minutes=5)


@dataclass(frozen=True)
class IssuedSession:
    access_token: str
    expires_in: int
    refresh_token: str
    client: str = "web"
    family_id: uuid.UUID | None = None


@dataclass(frozen=True)
class SessionInfo:
    """One signed-in browser or phone (a refresh token family)."""

    id: uuid.UUID
    client: str
    device_name: str | None
    user_agent: str | None
    started_at: object
    last_used_at: object


def _ttl_days(client: str) -> int:
    s = get_settings()
    return s.mobile_refresh_token_ttl_days if client == "mobile" else s.refresh_token_ttl_days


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
    db: Session,
    user: User,
    user_agent: str | None,
    family_id: uuid.UUID | None = None,
    client: str = "web",
    device_name: str | None = None,
) -> IssuedSession:
    """Mint an access token and a new refresh token (new family unless `family_id` is given)."""
    raw = new_refresh_token()
    family = family_id or uuid.uuid4()
    db.add(
        RefreshToken(
            user_id=user.id,
            family_id=family,
            token_hash=hash_refresh_token(raw),
            expires_at=utcnow() + timedelta(days=_ttl_days(client)),
            user_agent=(user_agent or "")[:255] or None,
            client=client,
            device_name=(device_name or "").strip()[:100] or None,
        )
    )
    access, ttl = create_access_token(user.id, user.role, sid=family)
    return IssuedSession(access_token=access, expires_in=ttl, refresh_token=raw, client=client, family_id=family)


def active_sessions(db: Session, user_id: uuid.UUID, client: str | None = None) -> list[SessionInfo]:
    """The user's signed-in browsers and phones, most recently used first. A session is one refresh token
    family; its start is its first token and its last use is its newest token (each refresh makes one)."""
    now = utcnow()
    stmt = (
        select(
            RefreshToken.family_id,
            func.max(RefreshToken.client),
            func.max(RefreshToken.device_name),
            func.max(RefreshToken.user_agent),
            func.min(RefreshToken.created_at),
            func.max(RefreshToken.created_at),
        )
        .where(RefreshToken.user_id == user_id)
        .group_by(RefreshToken.family_id)
        .having(func.count().filter(and_(RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now)) > 0)
        .order_by(func.max(RefreshToken.created_at).desc())
    )
    rows = [SessionInfo(*r) for r in db.execute(stmt)]
    return [r for r in rows if client is None or r.client == client]


def revoke_session(db: Session, user_id: uuid.UUID, session_id: uuid.UUID) -> bool:
    """Sign one of the user's own sessions out. False if it is not theirs or not active."""
    if not any(s.id == session_id for s in active_sessions(db, user_id)):
        return False
    revoke_family(db, session_id)
    return True


def enforce_mobile_session_cap(db: Session, user_id: uuid.UUID) -> int:
    """Make room for one more phone: sign out the least recently used ones beyond the limit."""
    limit = get_settings().max_mobile_sessions
    phones = active_sessions(db, user_id, client="mobile")
    dropped = 0
    for old in reversed(phones[limit - 1 :]):  # keep limit-1 so the new one makes `limit`
        revoke_family(db, old.id)
        dropped += 1
    return dropped


def rotate(
    db: Session, raw_token: str, user_agent: str | None, ip: str | None, expect_client: str = "web"
) -> tuple[User, IssuedSession]:
    """Exchange a refresh token for a new session, or raise 401. Commits on every path it changes data.

    A web token is only accepted from the cookie and a mobile token only from the request body
    (`expect_client` says which door it came through), so neither kind can be replayed through the other.
    """
    row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update()  # two simultaneous refreshes of one token are handled one after the other
    )
    if row is None or row.revoked_at is not None or row.expires_at <= utcnow() or row.client != expect_client:
        raise _unauthorized("Session expired. Sign in again.")

    # Renewing on use is what keeps an active phone signed in, but one session cannot go on forever.
    started = db.scalar(select(func.min(RefreshToken.created_at)).where(RefreshToken.family_id == row.family_id))
    if started is not None and utcnow() - started > timedelta(days=get_settings().session_max_days):
        revoke_family(db, row.family_id)
        db.commit()
        raise _unauthorized("Session expired. Sign in again.")

    grace = MOBILE_REFRESH_REUSE_GRACE if row.client == "mobile" else REFRESH_REUSE_GRACE
    if row.used_at is not None and utcnow() - row.used_at > grace:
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
    session = issue_session(
        db, user, user_agent, family_id=row.family_id, client=row.client, device_name=row.device_name
    )
    db.commit()
    return user, session


def end_session(db: Session, raw_token: str | None) -> RefreshToken | None:
    """Revoke the session family of this refresh token (no error if it is unknown). Returns the token row so
    the caller knows whose session it was."""
    if not raw_token:
        return None
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token)))
    if row is not None:
        revoke_family(db, row.family_id)
        db.commit()
    return row
