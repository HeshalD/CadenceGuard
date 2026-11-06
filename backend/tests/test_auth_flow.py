"""Sign-in, sessions and user management against a real, throwaway PostgreSQL.

Same safety rule as test_migrations.py: runs only when DATABASE_URL names a database ending in _test.
"""

import io
import os
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.main import app
from app.platform_services.users import service as users
from app.shared.accounts import UserError

DB_URL = os.environ.get("DATABASE_URL", "")
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

pytestmark = [
    pytest.mark.real_auth,
    pytest.mark.skipif(
        not (DB_URL.startswith("postgresql") and (make_url(DB_URL).database or "").endswith("_test")),
        reason="needs DATABASE_URL pointing at a throwaway PostgreSQL database whose name ends in _test",
    ),
]

GOOD = "correct-horse-battery-staple"
ADMIN = "boss@example.com"


@pytest.fixture()
def db_engine():
    eng = create_engine(DB_URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "migrations"))
    command.upgrade(cfg, "head")
    yield eng
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    eng.dispose()


@pytest.fixture()
def db(db_engine):
    with Session(db_engine) as s:
        yield s


@pytest.fixture()
def client(db_engine):
    # https so the Secure refresh cookie is sent back, as it is in production.
    return TestClient(app, base_url="https://testserver")


def make_user(db: Session, email: str = ADMIN, role: str = "admin", password: str = GOOD, name: str = "Test User"):
    u = users.create_user(db, email=email, full_name=name, password=password, role=role)
    db.commit()
    return u


def login(client: TestClient, email: str = ADMIN, password: str = GOOD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def auth(resp) -> dict[str, str]:
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def refresh_cookie(client: TestClient) -> str:
    return next(c.value for c in client.cookies.jar if c.name == "cg_refresh")


def refresh_with(token: str):
    """Call /refresh presenting exactly this cookie, from a fresh client with an empty cookie jar."""
    c = TestClient(app, base_url="https://testserver")
    return c.post("/api/v1/auth/refresh", headers={"Cookie": f"cg_refresh={token}"})


def count(db_engine, sql: str, **params) -> int:
    with db_engine.connect() as c:
        return c.execute(text(sql), params).scalar_one()


# ----------------------------------------------------------------- sign in


def test_login_success_sets_a_hardened_cookie_and_returns_a_token(db, db_engine, client) -> None:
    make_user(db)
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 900
    assert body["user"]["email"] == ADMIN and body["user"]["role"] == "admin"
    assert "password" not in r.text and "refresh" not in r.text  # nothing sensitive in the JSON

    cookie = r.headers["set-cookie"].lower()
    assert "cg_refresh=" in cookie and "httponly" in cookie and "secure" in cookie
    assert "samesite=strict" in cookie and "path=/api/v1/auth" in cookie
    assert count(db_engine, "SELECT count(*) FROM audit_log WHERE action='login_ok'") == 1
    assert count(db_engine, "SELECT count(*) FROM users WHERE last_login_at IS NOT NULL") == 1


def test_the_refresh_token_is_stored_hashed_only(db, db_engine, client) -> None:
    make_user(db)
    login(client)
    raw = refresh_cookie(client)
    assert count(db_engine, "SELECT count(*) FROM refresh_tokens WHERE token_hash = :t", t=raw) == 0
    assert count(db_engine, "SELECT count(*) FROM refresh_tokens") == 1


def test_login_failures_are_indistinguishable(db, client) -> None:
    make_user(db)
    wrong_pw = login(client, password="not-the-password-1")
    no_user = login(client, email="nobody@example.com")
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()


def test_email_is_case_and_space_insensitive(db, client) -> None:
    make_user(db)
    assert login(client, email="  BOSS@Example.COM ").status_code == 200


def test_deactivated_user_cannot_sign_in(db, client) -> None:
    u = make_user(db)
    u.is_active = False
    db.commit()
    assert login(client).status_code == 401


def test_too_many_failures_throttle_even_the_right_password(db, client) -> None:
    make_user(db)
    for _ in range(5):
        assert login(client, password="wrong-wrong-wrong").status_code == 401
    blocked = login(client)  # correct password, but the account is cooling down
    assert blocked.status_code == 429 and "Retry-After" in blocked.headers
    assert login(client, email="other@example.com").status_code == 401  # other emails are unaffected


def test_a_successful_sign_in_resets_the_failure_count(db, client) -> None:
    make_user(db)
    for _ in range(4):
        login(client, password="wrong-wrong-wrong")
    assert login(client).status_code == 200
    for _ in range(4):
        assert login(client, password="wrong-wrong-wrong").status_code == 401
    assert login(client).status_code == 200  # never reached 5 in a row


def test_login_validates_its_input(client) -> None:
    assert client.post("/api/v1/auth/login", json={"email": "no-at-sign", "password": "x"}).status_code == 422
    assert client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x" * 300}).status_code == 422
    assert client.post("/api/v1/auth/login", json={}).status_code == 422


# ------------------------------------------------------------ sign-in portals


def portal_login(client: TestClient, portal: str | None, email: str = ADMIN, password: str = GOOD):
    body = {"email": email, "password": password}
    if portal is not None:
        body["portal"] = portal
    return client.post("/api/v1/auth/login", json=body)


@pytest.mark.parametrize("role", ["viewer", "operator", "admin"])
def test_portal_admits_only_its_own_role(db, db_engine, client, role) -> None:
    for r in ("viewer", "operator", "admin"):
        make_user(db, email=f"{r}@example.com", role=r)
    for portal in ("viewer", "operator", "admin"):
        c = TestClient(app, base_url="https://testserver")
        resp = portal_login(c, portal, email=f"{role}@example.com")
        if portal == role:
            assert resp.status_code == 200 and resp.json()["user"]["role"] == role
        else:
            assert resp.status_code == 403
            article = "an" if role[0] in "aeiou" else "a"
            assert f"This is {article} {role} account. Use the {role} sign-in page." == resp.json()["detail"]


def test_a_refused_portal_creates_no_session_and_is_audited(db, db_engine, client) -> None:
    make_user(db, email="v@example.com", role="viewer")
    r = portal_login(client, "admin", email="v@example.com")
    assert r.status_code == 403
    assert "set-cookie" not in r.headers and "access_token" not in r.text
    assert count(db_engine, "SELECT count(*) FROM refresh_tokens") == 0
    assert count(db_engine, "SELECT count(*) FROM audit_log WHERE action='login_wrong_portal'") == 1
    assert count(db_engine, "SELECT count(*) FROM users WHERE last_login_at IS NOT NULL") == 0


def test_a_wrong_password_on_any_portal_looks_the_same_as_before(db, client) -> None:
    make_user(db, role="admin")
    r = portal_login(client, "viewer", password="not-the-password-1")
    assert r.status_code == 401 and r.json()["detail"] == "Incorrect email or password."  # no role hint


def test_login_without_a_portal_still_works_and_unknown_portals_are_rejected(db, client) -> None:
    make_user(db)
    assert portal_login(client, None).status_code == 200
    assert portal_login(client, "superuser").status_code == 422


# ----------------------------------------------------------------- /me


def test_me_returns_the_current_user_and_needs_a_token(db, client) -> None:
    make_user(db)
    assert client.get("/api/v1/auth/me").status_code == 401
    r = client.get("/api/v1/auth/me", headers=auth(login(client)))
    assert r.status_code == 200 and r.json()["email"] == ADMIN


def test_me_rejects_a_user_deactivated_after_signing_in(db, client) -> None:
    u = make_user(db)
    headers = auth(login(client))
    u.is_active = False
    db.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


# --------------------------------------------------------------- refresh


def test_refresh_rotates_the_token_and_returns_a_new_access_token(db, client) -> None:
    make_user(db)
    login(client)
    first = refresh_cookie(client)
    r = client.post("/api/v1/auth/refresh")
    assert r.status_code == 200 and r.json()["user"]["email"] == ADMIN
    assert refresh_cookie(client) != first
    assert client.get("/api/v1/auth/me", headers=auth(r)).status_code == 200


def test_refresh_without_a_cookie_is_401(client) -> None:
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_cookie_is_not_sent_to_other_api_paths(db, client) -> None:
    make_user(db)
    login(client)
    # The cookie is scoped to /api/v1/auth, so an ordinary API call carries no refresh token.
    r = client.get("/api/v1/a1_mechanical/health")
    assert r.status_code == 401 and "cg_refresh" not in r.request.headers.get("cookie", "")


def test_a_rotated_token_replayed_right_away_is_tolerated_as_a_race(db, client) -> None:
    make_user(db)
    login(client)
    old = refresh_cookie(client)
    assert client.post("/api/v1/auth/refresh").status_code == 200  # tab A
    assert refresh_with(old).status_code == 200  # tab B, a moment later, still holding the old cookie


def test_a_rotated_token_replayed_later_revokes_the_whole_session(db, db_engine, client) -> None:
    make_user(db)
    login(client)
    stolen = refresh_cookie(client)
    assert client.post("/api/v1/auth/refresh").status_code == 200  # the real user rotates it
    newest = refresh_cookie(client)
    with db_engine.begin() as c:  # pretend that happened a minute ago
        c.execute(text("UPDATE refresh_tokens SET used_at = now() - interval '60 seconds' WHERE used_at IS NOT NULL"))

    assert refresh_with(stolen).status_code == 401  # the thief is refused...
    assert refresh_with(newest).status_code == 401  # ...and the legitimate session is ended too
    assert count(db_engine, "SELECT count(*) FROM audit_log WHERE action='refresh_reuse_detected'") == 1


def test_an_expired_refresh_token_is_refused(db, db_engine, client) -> None:
    make_user(db)
    login(client)
    with db_engine.begin() as c:
        c.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '1 minute'"))
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_ends_for_a_user_deactivated_meanwhile(db, client) -> None:
    u = make_user(db)
    login(client)
    u.is_active = False
    db.commit()
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_picks_up_a_role_change(db, client) -> None:
    u = make_user(db, role="viewer")
    login(client)
    u.role = "operator"
    db.commit()
    assert client.post("/api/v1/auth/refresh").json()["user"]["role"] == "operator"


# ---------------------------------------------------------------- logout


def test_logout_revokes_the_session_and_clears_the_cookie(db, client) -> None:
    make_user(db)
    login(client)
    token = refresh_cookie(client)
    r = client.post("/api/v1/auth/logout")
    assert r.status_code == 204
    assert refresh_with(token).status_code == 401
    assert client.post("/api/v1/auth/logout").status_code == 204  # idempotent


# --------------------------------------------------------- change password


def test_change_password_flow(db, client) -> None:
    make_user(db)
    headers = auth(login(client))
    old_refresh = refresh_cookie(client)
    change = "/api/v1/auth/change-password"

    assert client.post(change, headers=headers, json={"current_password": "wrong-wrong-wrong", "new_password": "a-new-passphrase-1"}).status_code == 403
    assert client.post(change, headers=headers, json={"current_password": GOOD, "new_password": "short"}).status_code == 422
    assert client.post(change, json={"current_password": GOOD, "new_password": "a-new-passphrase-1"}).status_code == 401

    assert client.post(change, headers=headers, json={"current_password": GOOD, "new_password": "a-new-passphrase-1"}).status_code == 204
    assert login(client, password=GOOD).status_code == 401
    assert login(client, password="a-new-passphrase-1").status_code == 200
    assert refresh_with(old_refresh).status_code == 401  # every earlier session was ended


# ------------------------------------------------------------- user admin


def test_only_admins_can_manage_users(db, client) -> None:
    make_user(db, role="operator", email="op@example.com")
    headers = auth(login(client, email="op@example.com"))
    assert client.get("/api/v1/users", headers=headers).status_code == 403
    assert client.post("/api/v1/users", headers=headers, json={}).status_code == 403
    assert client.get("/api/v1/users").status_code == 401


def test_admin_creates_lists_and_edits_users(db, client) -> None:
    make_user(db)
    headers = auth(login(client))
    new = {"email": "New.Person@Example.com", "full_name": "New Person", "password": "a-fine-passphrase-9", "role": "operator"}

    created = client.post("/api/v1/users", headers=headers, json=new)
    assert created.status_code == 201 and created.json()["email"] == "new.person@example.com"
    assert "password" not in created.text
    assert client.post("/api/v1/users", headers=headers, json=new).status_code == 409  # duplicate
    assert client.post("/api/v1/users", headers=headers, json={**new, "email": "b@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/v1/users", headers=headers, json={**new, "email": "c@example.com", "role": "root"}).status_code == 422

    assert {u["email"] for u in client.get("/api/v1/users", headers=headers).json()} == {ADMIN, "new.person@example.com"}
    assert login(client, email="new.person@example.com", password="a-fine-passphrase-9").status_code == 200

    uid = created.json()["id"]
    edited = client.patch(f"/api/v1/users/{uid}", headers=headers, json={"role": "viewer", "full_name": "Renamed"})
    assert edited.status_code == 200 and edited.json()["role"] == "viewer" and edited.json()["full_name"] == "Renamed"
    assert client.patch(f"/api/v1/users/{uuid.uuid4()}", headers=headers, json={"role": "viewer"}).status_code == 404


def test_deactivating_a_user_ends_their_sessions(db, client) -> None:
    make_user(db)
    victim = make_user(db, email="v@example.com", role="viewer")
    other = TestClient(app, base_url="https://testserver")
    login(other, email="v@example.com")
    token = refresh_cookie(other)

    headers = auth(login(client))
    r = client.patch(f"/api/v1/users/{victim.id}", headers=headers, json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert refresh_with(token).status_code == 401
    assert login(other, email="v@example.com").status_code == 401


def test_an_admin_cannot_demote_or_deactivate_themselves(db, client) -> None:
    me = make_user(db)
    headers = auth(login(client))
    assert client.patch(f"/api/v1/users/{me.id}", headers=headers, json={"role": "viewer"}).status_code == 409
    assert client.patch(f"/api/v1/users/{me.id}", headers=headers, json={"is_active": False}).status_code == 409


def test_the_last_active_admin_cannot_be_removed(db) -> None:
    only_admin = make_user(db)
    not_admin = make_user(db, email="op@example.com", role="operator")
    with pytest.raises(UserError) as e:
        users.update_user(db, only_admin, actor=not_admin, is_active=False)
    assert e.value.status_code == 409
    with pytest.raises(UserError):
        users.update_user(db, only_admin, actor=not_admin, role="viewer")
    make_user(db, email="second@example.com")  # with a second admin the change is allowed
    users.update_user(db, only_admin, actor=not_admin, role="viewer")


def test_admin_can_reset_a_password_and_sessions_end(db, client) -> None:
    make_user(db)
    target = make_user(db, email="t@example.com", role="viewer")
    other = TestClient(app, base_url="https://testserver")
    login(other, email="t@example.com")
    token = refresh_cookie(other)

    headers = auth(login(client))
    url = f"/api/v1/users/{target.id}/password"
    assert client.post(url, headers=headers, json={"new_password": "short"}).status_code == 422
    assert client.post(url, headers=headers, json={"new_password": "an-admin-chosen-passphrase"}).status_code == 204
    assert refresh_with(token).status_code == 401
    assert login(other, email="t@example.com", password="an-admin-chosen-passphrase").status_code == 200


def test_a_demoted_admin_loses_user_management_immediately(db, client) -> None:
    admin = make_user(db)
    make_user(db, email="second@example.com")
    headers = auth(login(client))  # token still says admin
    admin.role = "viewer"
    db.commit()
    assert client.get("/api/v1/users", headers=headers).status_code == 403  # the database wins


def test_actions_are_audited(db, db_engine, client) -> None:
    make_user(db)
    headers = auth(login(client))
    client.post("/api/v1/users", headers=headers, json={"email": "z@example.com", "full_name": "Z", "password": "a-fine-passphrase-9"})
    with db_engine.connect() as c:
        actions = {r[0] for r in c.execute(text("SELECT action FROM audit_log"))}
    assert {"login_ok", "user_created"} <= actions


# --------------------------------------------------------------------- CLI


def test_cli_creates_an_admin_who_can_then_sign_in(db_engine, client, monkeypatch, capsys) -> None:
    from app import cli

    monkeypatch.setattr("sys.stdin", io.StringIO(GOOD + "\n"))
    cli.main(["create-admin", "--email", "First@Example.com", "--name", "First Admin", "--password-stdin"])
    assert "Created admin first@example.com" in capsys.readouterr().out
    r = login(client, email="first@example.com")
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"

    monkeypatch.setattr("sys.stdin", io.StringIO(GOOD + "\n"))
    with pytest.raises(SystemExit) as dup:
        cli.main(["create-admin", "--email", "first@example.com", "--name", "Again", "--password-stdin"])
    assert "already exists" in str(dup.value)

    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    with pytest.raises(SystemExit) as weak:
        cli.main(["create-user", "--email", "w@example.com", "--name", "W", "--password-stdin"])
    assert "at least 12" in str(weak.value)

    monkeypatch.setattr("sys.stdin", io.StringIO("a-brand-new-passphrase\n"))
    cli.main(["set-password", "--email", "first@example.com", "--password-stdin"])
    assert login(client, email="first@example.com", password="a-brand-new-passphrase").status_code == 200
