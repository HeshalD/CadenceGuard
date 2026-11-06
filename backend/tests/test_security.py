"""Password hashing and token primitives. No database."""

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core import security
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    new_refresh_token,
    password_problems,
    verify_password,
)


def test_password_round_trip_and_wrong_password() -> None:
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct horse battery")
    assert not verify_password(h, "correct horse batterY")
    assert not needs_rehash(h)


def test_unknown_user_never_verifies_but_still_costs_a_hash() -> None:
    assert verify_password(None, "anything at all") is False


def test_garbage_hash_is_rejected_not_raised() -> None:
    assert verify_password("not-a-hash", "whatever") is False


def test_same_password_hashes_differently_each_time() -> None:
    assert hash_password("a long enough password") != hash_password("a long enough password")


@pytest.mark.parametrize(
    "password,email,fragment",
    [
        ("short", "", "at least 12"),
        ("x" * 129, "", "at most 128"),
        (" padded-password ", "", "spaces"),
        ("alexander@example.com", "alexander@example.com", "email"),
        ("my-alexander-password", "alexander@example.com", "email"),
    ],
)
def test_password_policy_rejects(password: str, email: str, fragment: str) -> None:
    assert any(fragment in p for p in password_problems(password, email))


def test_password_policy_accepts_a_long_passphrase() -> None:
    assert password_problems("purple-giraffe-eats-lunch", "dana@example.com") == []


def test_access_token_round_trip() -> None:
    uid = uuid.uuid4()
    token, ttl = create_access_token(uid, "operator")
    claims = decode_access_token(token)
    assert claims.user_id == uid and claims.role == "operator"
    assert ttl == 15 * 60


def test_expired_access_token_is_rejected() -> None:
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    token, _ = create_access_token(uuid.uuid4(), "viewer", now=old)
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_tampered_access_token_is_rejected() -> None:
    token, _ = create_access_token(uuid.uuid4(), "viewer")
    head, body, sig = token.split(".")
    forged = ".".join([head, body, sig[:-2] + ("AA" if not sig.endswith("AA") else "BB")])
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_token_signed_with_another_secret_is_rejected() -> None:
    now = datetime.now(timezone.utc)
    forged = jwt.encode(
        {"iss": "cadenceguard", "typ": "access", "sub": str(uuid.uuid4()), "role": "admin",
         "iat": now, "exp": now + timedelta(minutes=5)},
        "some-other-secret-that-is-long-enough-123456", algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(forged)


def test_unsigned_alg_none_token_is_rejected() -> None:
    now = datetime.now(timezone.utc)
    unsigned = jwt.encode(
        {"iss": "cadenceguard", "typ": "access", "sub": str(uuid.uuid4()), "role": "admin",
         "iat": now, "exp": now + timedelta(minutes=5)},
        key=None, algorithm="none",
    )
    with pytest.raises(TokenError):
        decode_access_token(unsigned)


def test_wrong_type_or_role_or_issuer_is_rejected() -> None:
    now = datetime.now(timezone.utc)
    base = {"iss": "cadenceguard", "typ": "access", "sub": str(uuid.uuid4()), "role": "viewer",
            "iat": now, "exp": now + timedelta(minutes=5)}
    secret = security._signing_secret()
    for change in ({"typ": "refresh"}, {"role": "root"}, {"iss": "someone-else"}):
        with pytest.raises(TokenError):
            decode_access_token(jwt.encode({**base, **change}, secret, algorithm="HS256"))


def test_garbage_is_rejected() -> None:
    for junk in ("", "abc", "a.b.c", "Bearer x"):
        with pytest.raises(TokenError):
            decode_access_token(junk)


def test_refresh_tokens_are_random_and_only_their_hash_is_stable() -> None:
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b and len(a) >= 60
    assert hash_refresh_token(a) == hash_refresh_token(a)
    assert hash_refresh_token(a) != hash_refresh_token(b)
    assert a not in hash_refresh_token(a) and len(hash_refresh_token(a)) == 64
