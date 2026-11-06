"""Phone sign-in: refresh tokens in the body, 90 day sessions, device list, limits and revocation.

Needs a throwaway PostgreSQL like the other database tests (DATABASE_URL naming a *_test database).
"""

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.security import decode_access_token, hash_refresh_token
from app.db.models import AuditLog, DeviceToken, RefreshToken
from app.main import app

from tests.test_auth_flow import ADMIN, GOOD, auth, client, db, db_engine, login, make_user  # noqa: F401

DB_URL = os.environ.get("DATABASE_URL", "")
pytestmark = [
    pytest.mark.real_auth,
    pytest.mark.skipif(
        not (DB_URL.startswith("postgresql") and (make_url(DB_URL).database or "").endswith("_test")),
        reason="needs DATABASE_URL pointing at a throwaway PostgreSQL database whose name ends in _test",
    ),
]


def phone() -> TestClient:
    """A fresh client with its own (empty) cookie jar: an app, not a browser."""
    return TestClient(app, base_url="https://testserver")


def mobile_login(c: TestClient, email=ADMIN, password=GOOD, device="Pixel 8", **extra):
    return c.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "client": "mobile", "device_name": device, **extra},
    )


def refresh_with(c: TestClient, token: str):
    return c.post("/api/v1/auth/refresh", json={"refresh_token": token})


def rows(db, **where):
    stmt = select(RefreshToken).order_by(RefreshToken.created_at)
    for k, v in where.items():
        stmt = stmt.where(getattr(RefreshToken, k) == v)
    db.expire_all()
    return list(db.scalars(stmt))


def age_tokens(db_engine, family, **cols):
    """Make a family's tokens look older: shift the given timestamp columns back by the given timedelta."""
    sets = ", ".join(f"{c} = {c} - make_interval(secs => :{c})" for c in cols)
    with db_engine.begin() as conn:
        conn.execute(
            text(f"UPDATE refresh_tokens SET {sets} WHERE family_id = :fam"),
            {**{c: v.total_seconds() for c, v in cols.items()}, "fam": family},
        )


# ------------------------------------------------------------------ signing in


def test_a_phone_gets_its_refresh_token_in_the_body_and_no_cookie(db) -> None:
    make_user(db)
    c = phone()
    r = mobile_login(c)
    assert r.status_code == 200
    body = r.json()
    assert len(body["refresh_token"]) >= 40 and body["refresh_expires_in"] == 90 * 86400
    assert "set-cookie" not in r.headers and not c.cookies
    assert body["user"]["email"] == ADMIN and body["access_token"]


def test_a_browser_still_gets_only_a_cookie(db, client) -> None:
    make_user(db)
    r = login(client)
    assert "cg_refresh" in r.headers["set-cookie"] and "httponly" in r.headers["set-cookie"].lower()
    assert "refresh_token" not in r.json() and "refresh_expires_in" not in r.json()  # never mentioned to scripts


def test_the_phone_session_is_stored_hashed_with_its_device_and_ninety_days(db) -> None:
    make_user(db)
    token = mobile_login(phone(), device="  Pixel 8  ").json()["refresh_token"]
    (row,) = rows(db)
    assert row.token_hash == hash_refresh_token(token) and token not in row.token_hash
    assert row.client == "mobile" and row.device_name == "Pixel 8"
    days = (row.expires_at - datetime.now(timezone.utc)).total_seconds() / 86400
    assert 89.9 < days <= 90.0


def test_web_sessions_keep_their_own_lifetime(db, client) -> None:
    make_user(db)
    login(client)
    (row,) = rows(db)
    days = (row.expires_at - datetime.now(timezone.utc)).total_seconds() / 86400
    assert row.client == "web" and 13.9 < days <= 14.0


@pytest.mark.parametrize("role", ["viewer", "operator", "admin"])
def test_every_role_can_sign_in_on_a_phone(db, role) -> None:
    make_user(db, email=f"{role}@example.com", role=role)
    r = mobile_login(phone(), email=f"{role}@example.com")
    assert r.status_code == 200 and r.json()["user"]["role"] == role


def test_a_phone_can_still_ask_for_a_specific_role(db) -> None:
    make_user(db, role="viewer")
    r = mobile_login(phone(), portal="admin")
    assert r.status_code == 403
    assert rows(db) == []


def test_a_wrong_password_on_a_phone_is_the_same_generic_error(db) -> None:
    make_user(db)
    r = mobile_login(phone(), password="not-the-password-1234")
    assert r.status_code == 401 and r.json()["detail"] == "Incorrect email or password."


def test_the_access_token_names_its_session(db) -> None:
    make_user(db)
    body = mobile_login(phone()).json()
    (row,) = rows(db)
    assert decode_access_token(body["access_token"]).sid == row.family_id


def test_a_long_device_name_is_refused(db) -> None:
    make_user(db)
    assert mobile_login(phone(), device="x" * 101).status_code == 422


# ------------------------------------------------------------------ refreshing


def test_refresh_by_body_rotates_the_token_and_keeps_the_session(db) -> None:
    make_user(db)
    c = phone()
    first = mobile_login(c).json()["refresh_token"]
    r = refresh_with(c, first)
    assert r.status_code == 200
    second = r.json()["refresh_token"]
    assert second != first and r.json()["refresh_expires_in"] == 90 * 86400 and "set-cookie" not in r.headers
    assert len({row.family_id for row in rows(db)}) == 1  # still one session
    assert refresh_with(c, second).status_code == 200


def test_each_refresh_renews_the_ninety_days(db, db_engine) -> None:
    make_user(db)
    c = phone()
    first = mobile_login(c).json()["refresh_token"]
    (row,) = rows(db)
    age_tokens(db_engine, row.family_id, created_at=timedelta(days=60), expires_at=timedelta(days=60))
    r = refresh_with(c, first)
    assert r.status_code == 200
    newest = rows(db)[-1]
    days = (newest.expires_at - datetime.now(timezone.utc)).total_seconds() / 86400
    assert 89.9 < days <= 90.0  # 90 days from now, not from the sign-in


def test_an_expired_phone_token_is_refused(db, db_engine) -> None:
    make_user(db)
    c = phone()
    token = mobile_login(c).json()["refresh_token"]
    with db_engine.begin() as conn:
        conn.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '1 minute'"))
    assert refresh_with(c, token).status_code == 401


def test_a_session_cannot_be_renewed_forever(db, db_engine) -> None:
    make_user(db)
    c = phone()
    token = mobile_login(c).json()["refresh_token"]
    (row,) = rows(db)
    age_tokens(db_engine, row.family_id, created_at=timedelta(days=get_settings().session_max_days + 1))
    r = refresh_with(c, token)
    assert r.status_code == 401
    assert all(x.revoked_at is not None for x in rows(db))


def test_refresh_without_a_token_or_with_garbage_is_401(db) -> None:
    make_user(db)
    c = phone()
    assert c.post("/api/v1/auth/refresh").status_code == 401
    assert refresh_with(c, "x" * 50).status_code == 401
    assert c.post("/api/v1/auth/refresh", json={"refresh_token": "short"}).status_code == 422


def test_a_phone_token_is_not_accepted_from_a_cookie(db) -> None:
    make_user(db)
    token = mobile_login(phone()).json()["refresh_token"]
    browser = phone()
    browser.cookies.set("cg_refresh", token, path="/api/v1/auth")
    assert browser.post("/api/v1/auth/refresh").status_code == 401
    assert all(r.revoked_at is None for r in rows(db))  # refused, but the phone's session is untouched


def test_a_browser_token_is_not_accepted_from_a_body(db, client) -> None:
    make_user(db)
    login(client)
    web_token = client.cookies.get("cg_refresh", path="/api/v1/auth")
    attacker = phone()
    assert refresh_with(attacker, web_token).status_code == 401
    assert all(r.revoked_at is None for r in rows(db))


def test_a_replayed_phone_token_after_the_grace_period_ends_the_session(db, db_engine) -> None:
    make_user(db)
    c = phone()
    first = mobile_login(c).json()["refresh_token"]
    second = refresh_with(c, first).json()["refresh_token"]
    (row,) = rows(db, token_hash=hash_refresh_token(first))
    age_tokens(db_engine, row.family_id, used_at=timedelta(minutes=10))
    assert refresh_with(c, first).status_code == 401  # a thief (or a very late retry)
    assert refresh_with(c, second).status_code == 401  # and the real session is gone too
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "refresh_reuse_detected")) is not None


def test_a_phone_retrying_after_a_lost_reply_gets_five_minutes_of_grace(db, db_engine) -> None:
    make_user(db)
    c = phone()
    first = mobile_login(c).json()["refresh_token"]
    assert refresh_with(c, first).status_code == 200  # the reply never reached the phone...
    (row,) = rows(db, token_hash=hash_refresh_token(first))
    age_tokens(db_engine, row.family_id, used_at=timedelta(minutes=2))
    assert refresh_with(c, first).status_code == 200  # ...so it retries with the same token two minutes later


def test_a_deactivated_user_cannot_refresh_on_a_phone(db, db_engine) -> None:
    make_user(db)
    c = phone()
    token = mobile_login(c).json()["refresh_token"]
    with db_engine.begin() as conn:
        conn.execute(text("UPDATE users SET is_active = false"))
    assert refresh_with(c, token).status_code == 401


# ------------------------------------------------------------------ the device list


def test_my_sessions_lists_phones_and_browsers_and_marks_this_one(db, client) -> None:
    make_user(db)
    login(client)
    c = phone()
    body = mobile_login(c, device="Pixel 8").json()
    mine = c.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {body['access_token']}"}).json()
    assert {s["client"] for s in mine} == {"web", "mobile"}
    phone_session = next(s for s in mine if s["client"] == "mobile")
    assert phone_session["current"] is True and phone_session["device_name"] == "Pixel 8"
    assert [s["current"] for s in mine].count(True) == 1
    assert mine[0]["client"] == "mobile"  # most recently used first


def test_sessions_need_sign_in_and_show_only_my_own(db) -> None:
    make_user(db)
    make_user(db, email="other@example.com", role="viewer")
    assert phone().get("/api/v1/auth/sessions").status_code == 401
    other = mobile_login(phone(), email="other@example.com").json()
    mine = phone().get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {other['access_token']}"}).json()
    assert len(mine) == 1


def test_a_refresh_updates_last_used_without_adding_a_session(db) -> None:
    make_user(db)
    c = phone()
    body = mobile_login(c).json()
    r = refresh_with(c, body["refresh_token"]).json()
    mine = c.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {r['access_token']}"}).json()
    assert len(mine) == 1 and mine[0]["last_used_at"] >= mine[0]["started_at"]


def test_i_can_sign_out_a_lost_phone_from_another_device(db) -> None:
    make_user(db)
    lost = phone()
    lost_body = mobile_login(lost, device="Lost phone").json()
    laptop = phone()
    laptop_body = mobile_login(laptop, device="Laptop").json()
    head = {"Authorization": f"Bearer {laptop_body['access_token']}"}
    sessions = laptop.get("/api/v1/auth/sessions", headers=head).json()
    lost_id = next(s["id"] for s in sessions if s["device_name"] == "Lost phone")
    assert laptop.delete(f"/api/v1/auth/sessions/{lost_id}", headers=head).status_code == 204
    assert refresh_with(lost, lost_body["refresh_token"]).status_code == 401  # cannot be renewed any more
    assert [s["device_name"] for s in laptop.get("/api/v1/auth/sessions", headers=head).json()] == ["Laptop"]
    assert refresh_with(laptop, laptop_body["refresh_token"]).status_code == 200  # the other phone is fine


def test_you_cannot_end_someone_elses_session_and_it_looks_like_not_found(db) -> None:
    make_user(db)
    make_user(db, email="other@example.com", role="operator")
    victim = mobile_login(phone(), email="other@example.com").json()
    (vrow,) = rows(db)
    me = mobile_login(phone()).json()
    r = phone().delete(f"/api/v1/auth/sessions/{vrow.family_id}", headers={"Authorization": f"Bearer {me['access_token']}"})
    assert r.status_code == 404
    assert refresh_with(phone(), victim["refresh_token"]).status_code == 200
    assert phone().delete(f"/api/v1/auth/sessions/{uuid.uuid4()}", headers={"Authorization": f"Bearer {me['access_token']}"}).status_code == 404


def test_ending_a_session_is_audited(db) -> None:
    make_user(db)
    body = mobile_login(phone()).json()
    (row,) = rows(db)
    head = {"Authorization": f"Bearer {body['access_token']}"}
    phone().delete(f"/api/v1/auth/sessions/{row.family_id}", headers=head)
    db.expire_all()
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "session_revoked")) is not None


# ------------------------------------------------------------------ limits


def test_the_eleventh_phone_signs_out_the_least_recently_used(db, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_mobile_sessions", 3)
    make_user(db)
    phones = [phone() for _ in range(4)]
    tokens = []
    for i, c in enumerate(phones):
        tokens.append(mobile_login(c, device=f"Phone {i}").json()["refresh_token"])
    # phone 0 is the oldest, so it was dropped when phone 3 signed in
    assert refresh_with(phones[0], tokens[0]).status_code == 401
    for i in (1, 2, 3):
        assert refresh_with(phones[i], tokens[i]).status_code == 200


def test_using_a_phone_protects_it_from_being_the_one_dropped(db, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_mobile_sessions", 2)
    make_user(db)
    a, b, c = phone(), phone(), phone()
    ta = mobile_login(a, device="A").json()["refresh_token"]
    tb = mobile_login(b, device="B").json()["refresh_token"]
    ta = refresh_with(a, ta).json()["refresh_token"]  # A is used after B signed in, so B is now the oldest
    mobile_login(c, device="C")
    assert refresh_with(b, tb).status_code == 401
    assert refresh_with(a, ta).status_code == 200


def test_browser_sessions_do_not_count_against_the_phone_limit(db, client, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_mobile_sessions", 1)
    make_user(db)
    login(client)
    mobile_login(phone())
    assert len(rows(db, client="web")) == 1 and all(r.revoked_at is None for r in rows(db, client="web"))


# ------------------------------------------------------------------ signing out


def test_logout_by_body_ends_the_session(db) -> None:
    make_user(db)
    c = phone()
    token = mobile_login(c).json()["refresh_token"]
    assert c.post("/api/v1/auth/logout", json={"refresh_token": token}).status_code == 204
    assert refresh_with(c, token).status_code == 401


def test_logout_also_forgets_this_phones_push_token(db) -> None:
    user = make_user(db)
    c = phone()
    body = mobile_login(c).json()
    tok = "ExponentPushToken[mine-1234567]"
    c.post("/api/v1/notifications/devices", headers={"Authorization": f"Bearer {body['access_token']}"},
           json={"token": tok, "platform": "android"})  # fmt: skip
    assert db.scalar(select(DeviceToken.user_id)) == user.id
    c.post("/api/v1/auth/logout", json={"refresh_token": body["refresh_token"], "push_token": tok})
    db.expire_all()
    assert db.scalar(select(DeviceToken.id)) is None


def test_logout_cannot_remove_someone_elses_push_token(db) -> None:
    make_user(db)
    other = make_user(db, email="other@example.com", role="viewer")
    db.add(DeviceToken(user_id=other.id, token="ExponentPushToken[theirs-12345]", platform="ios"))
    db.commit()
    c = phone()
    body = mobile_login(c).json()
    c.post("/api/v1/auth/logout", json={"refresh_token": body["refresh_token"], "push_token": "ExponentPushToken[theirs-12345]"})
    db.expire_all()
    assert db.scalar(select(DeviceToken.id)) is not None


def test_logout_with_an_unknown_token_is_harmless(db) -> None:
    assert phone().post("/api/v1/auth/logout", json={"refresh_token": "z" * 50}).status_code == 204


def test_a_browser_logout_still_works_as_before(db, client) -> None:
    make_user(db)
    login(client)
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_changing_the_password_signs_every_phone_out(db) -> None:
    make_user(db)
    c = phone()
    body = mobile_login(c).json()
    r = c.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {body['access_token']}"},
        json={"current_password": GOOD, "new_password": "amber-harbor-stripe-2027"},
    )
    assert r.status_code == 204
    assert refresh_with(c, body["refresh_token"]).status_code == 401


# ------------------------------------------------------------------ admins


def test_an_admin_can_sign_a_user_out_everywhere(db) -> None:
    make_user(db)
    victim = make_user(db, email="op@example.com", role="operator")
    c = phone()
    vbody = mobile_login(c, email="op@example.com").json()
    admin = mobile_login(phone()).json()
    r = phone().post(f"/api/v1/users/{victim.id}/revoke-sessions", headers={"Authorization": f"Bearer {admin['access_token']}"})
    assert r.status_code == 204
    assert refresh_with(c, vbody["refresh_token"]).status_code == 401
    db.expire_all()
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "sessions_revoked_by_admin")) is not None


def test_only_admins_can_revoke_other_peoples_sessions(db) -> None:
    make_user(db)
    op = make_user(db, email="op@example.com", role="operator")
    body = mobile_login(phone(), email="op@example.com").json()
    r = phone().post(f"/api/v1/users/{op.id}/revoke-sessions", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert r.status_code == 403
    assert phone().post(f"/api/v1/users/{uuid.uuid4()}/revoke-sessions").status_code == 401


def test_the_session_columns_are_enforced_by_the_database(db, db_engine) -> None:
    make_user(db)
    mobile_login(phone())
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        with db_engine.begin() as conn:
            conn.execute(text("UPDATE refresh_tokens SET client = 'tablet'"))
