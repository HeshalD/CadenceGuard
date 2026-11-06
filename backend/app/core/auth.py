"""FastAPI dependencies that protect routes. No database access: the signed access token is enough.

A user who is deactivated or demoted keeps their old access until it expires (15 minutes by default);
the refresh step and the admin endpoints re-check the database, so it cannot be extended.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import ROLE_RANK, TokenError, decode_access_token

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthUser:
    id: uuid.UUID
    role: str
    sid: uuid.UUID | None = None  # which sign-in session this request belongs to


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AuthUser:
    """The signed-in user from the `Authorization: Bearer <access token>` header, or 401."""
    if creds is None:
        raise _unauthorized("Not authenticated")
    try:
        claims = decode_access_token(creds.credentials)
    except TokenError:
        raise _unauthorized("Invalid or expired token") from None
    return AuthUser(id=claims.user_id, role=claims.role, sid=claims.sid)


def require_user(user: AuthUser = Depends(get_current_user)) -> AuthUser:
    """Any signed-in user."""
    return user


def require_role(minimum: str):
    """Dependency factory: the signed-in user must have at least the `minimum` role."""
    if minimum not in ROLE_RANK:
        raise ValueError(f"unknown role {minimum!r}")

    def dependency(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if ROLE_RANK.get(user.role, 0) < ROLE_RANK[minimum]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return dependency
