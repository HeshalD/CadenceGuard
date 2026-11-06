"""Password hashing and token helpers. No database or web framework in here."""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

log = logging.getLogger(__name__)

ROLES = ("viewer", "operator", "admin")  # ascending privilege
ROLE_RANK = {role: i for i, role in enumerate(ROLES, start=1)}

ISSUER = "cadenceguard"
ACCESS_TYPE = "access"

# ---------------------------------------------------------------- passwords

# Argon2id at OWASP's minimum profile (19 MiB, 2 passes, 1 lane). The default (64 MiB, 4 lanes) is
# needlessly heavy on a 2 GB host shared with the databases; this is still ~30 ms per hash.
_hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)

# Verified against when the email is unknown, so "no such user" costs the same time as "wrong password".
_DUMMY_HASH = _hasher.hash("cadenceguard-timing-equaliser")

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True if `password` matches. Always does a hash comparison, even for an unknown user."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def password_problems(password: str, email: str = "") -> list[str]:
    """Reasons a password is not acceptable (empty list = fine). Length matters more than complexity."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"must be at most {MAX_PASSWORD_LENGTH} characters")
    if password.strip() != password or not password.strip():
        problems.append("must not start or end with spaces")
    local = email.split("@")[0].lower()
    if email and (password.lower() == email.lower() or (len(local) >= 4 and local in password.lower())):
        problems.append("must not contain your email address")
    return problems


# ------------------------------------------------------------- access tokens

_ephemeral_secret: str | None = None


def _signing_secret() -> str:
    """JWT_SECRET, or (development only) a random per-process secret so the app still starts."""
    global _ephemeral_secret
    secret = get_settings().jwt_secret
    if secret:
        if len(secret) < 32:
            log.warning("JWT_SECRET is shorter than 32 characters; use at least 32 random characters.")
        return secret
    if _ephemeral_secret is None:
        _ephemeral_secret = secrets.token_urlsafe(48)
        log.warning("JWT_SECRET is not set: using a random secret that changes on every restart. Set it in .env.")
    return _ephemeral_secret


class TokenError(Exception):
    """The access token is missing, malformed, expired, or not ours."""


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    role: str
    sid: uuid.UUID | None = None  # the sign-in session (refresh token family) this token belongs to


def create_access_token(
    user_id: uuid.UUID, role: str, *, now: datetime | None = None, sid: uuid.UUID | None = None
) -> tuple[str, int]:
    """Return (token, lifetime in seconds)."""
    ttl = timedelta(minutes=get_settings().access_token_ttl_minutes)
    issued = now or datetime.now(timezone.utc)
    payload = {
        "iss": ISSUER,
        "typ": ACCESS_TYPE,
        "sub": str(user_id),
        "role": role,
        "iat": issued,
        "exp": issued + ttl,
    }
    if sid is not None:
        payload["sid"] = str(sid)
    return jwt.encode(payload, _signing_secret(), algorithm="HS256"), int(ttl.total_seconds())


def decode_access_token(token: str) -> AccessClaims:
    try:
        data = jwt.decode(
            token,
            _signing_secret(),
            algorithms=["HS256"],  # never trust the header's algorithm
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "iss"]},
            leeway=5,
        )
        if data.get("typ") != ACCESS_TYPE or data.get("role") not in ROLE_RANK:
            raise TokenError("wrong token type")
        sid = uuid.UUID(data["sid"]) if data.get("sid") else None
        return AccessClaims(user_id=uuid.UUID(data["sub"]), role=data["role"], sid=sid)
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise TokenError(str(exc)) from exc


# ------------------------------------------------------------ refresh tokens


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Only this hash is stored, so a database leak does not yield usable tokens."""
    return hashlib.sha256(token.encode()).hexdigest()
