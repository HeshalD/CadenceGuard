"""Production entry point: `python -m app.serve`.

Binds to 127.0.0.1 by default. Refuses to listen on any other interface unless
HTTP Basic Auth is configured (DASH_USER + DASH_PASSWORD), because the
dashboard has no login of its own.
"""

import ipaddress
import sys

import uvicorn

from app.core.config import get_settings


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def main() -> None:
    s = get_settings()
    if not _is_loopback(s.host) and not s.basic_auth_enabled:
        sys.exit(
            f"Refusing to bind to {s.host}: set DASH_USER and DASH_PASSWORD to enable "
            "HTTP Basic Auth before exposing the dashboard beyond localhost."
        )
    uvicorn.run("app.main:app", host=s.host, port=s.port, proxy_headers=False)


if __name__ == "__main__":
    main()
