"""Shared test setup.

Almost every existing test exercises an endpoint, and every endpoint now requires a signed-in user. So
by default each test runs as an admin (the auth dependency is overridden). Tests that check real
authentication opt out with `@pytest.mark.real_auth` (or `pytestmark = pytest.mark.real_auth`).
"""

import uuid

import pytest


@pytest.fixture(autouse=True)
def _signed_in_as_admin(request):
    if request.node.get_closest_marker("real_auth"):
        yield
        return
    from app.core.auth import AuthUser, get_current_user
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: AuthUser(id=uuid.uuid4(), role="admin")
    yield
    app.dependency_overrides.pop(get_current_user, None)
