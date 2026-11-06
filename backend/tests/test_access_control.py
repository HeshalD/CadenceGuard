"""Which routes need which role, using real tokens. No database needed (access tokens are stateless)."""

import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app

pytestmark = pytest.mark.real_auth

client = TestClient(app)


def bearer(role: str) -> dict[str, str]:
    token, _ = create_access_token(uuid.uuid4(), role)
    return {"Authorization": f"Bearer {token}"}


def test_protected_route_rejects_anonymous_with_a_bearer_challenge() -> None:
    r = client.get("/api/v1/a1_mechanical/health")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_protected_route_rejects_a_garbage_token() -> None:
    r = client.get("/api/v1/a1_mechanical/health", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401


def test_protected_route_rejects_a_basic_auth_header() -> None:
    r = client.get("/api/v1/a1_mechanical/health", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 401


@pytest.mark.parametrize("role", ["viewer", "operator", "admin"])
def test_any_signed_in_role_can_read(role: str) -> None:
    assert client.get("/api/v1/a1_mechanical/health", headers=bearer(role)).status_code == 200


def test_open_endpoints_stay_open() -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/auth/health").status_code == 200


@pytest.mark.parametrize("role,expected", [("viewer", 403), ("operator", 403), ("admin", 200)])
def test_users_router_is_admin_only(role: str, expected: int) -> None:
    assert client.get("/api/v1/users/health", headers=bearer(role)).status_code == expected
    assert client.get("/api/v1/users/health").status_code == 401


def test_every_api_route_is_protected_except_the_auth_endpoints() -> None:
    """Guards against someone adding a router and forgetting access control.

    The OpenAPI document lists every route and method, however the routers are nested.
    """
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/v1/") or path.startswith("/api/v1/auth/"):
            continue
        concrete = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)  # the auth check runs before the handler
        for method in operations:
            r = client.request(method.upper(), concrete)
            assert r.status_code == 401, f"{method.upper()} {path} answered {r.status_code} without a token"
            checked += 1
    assert checked > 10, f"only {checked} routes were checked; is the OpenAPI document empty?"
