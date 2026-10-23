"""Optional HTTP Basic Auth for the whole app, enabled by DASH_USER + DASH_PASSWORD."""

import base64
import secrets

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

# Liveness stays open so process supervisors can probe it; it exposes no data.
OPEN_PATHS = {"/health"}


class BasicAuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, username: str, password: str) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._user = username.encode()
        self._password = password.encode()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "OPTIONS" or request.url.path in OPEN_PATHS or self._authorised(request):
            return await call_next(request)
        return Response(
            "Authentication required",
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="CadenceGuard", charset="UTF-8"'},
        )

    def _authorised(self, request: Request) -> bool:
        header = request.headers.get("authorization", "")
        scheme, _, encoded = header.partition(" ")
        if scheme.lower() != "basic" or not encoded:
            return False
        try:
            user, _, password = base64.b64decode(encoded).partition(b":")
        except ValueError:
            return False
        # evaluate both comparisons so timing doesn't reveal which one failed
        ok_user = secrets.compare_digest(user, self._user)
        ok_password = secrets.compare_digest(password, self._password)
        return ok_user and ok_password
