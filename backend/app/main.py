import importlib
import pkgutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles

from app import components, platform_services
from app.core.auth import require_role, require_user
from app.core.basic_auth import BasicAuthMiddleware
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.shared.influx_read import close_read_client, open_read_client

setup_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    open_read_client()  # one reusable read-only client per process
    yield
    close_read_client()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=True,
    )
if settings.basic_auth_enabled:
    app.add_middleware(
        BasicAuthMiddleware,
        username=settings.dash_user,
        password=settings.dash_password.get_secret_value(),
    )


def _discover_routers(package) -> list[tuple[str, APIRouter]]:
    """Return (folder_name, router) for every subpackage that exposes `router`."""
    found = []
    for mod in pkgutil.iter_modules(package.__path__):
        if not mod.ispkg:
            continue
        module = importlib.import_module(f"{package.__name__}.{mod.name}")
        router = getattr(module, "router", None)
        if router is not None:
            found.append((mod.name, router))
    return found


# Who may call what. Every router requires a signed-in user unless listed here.
PUBLIC_ROUTERS = {"auth"}  # sign-in, refresh and sign-out; these guard themselves
ADMIN_ROUTERS = {"users"}


def _access_for(name: str) -> list:
    if name in PUBLIC_ROUTERS:
        return []
    if name in ADMIN_ROUTERS:
        return [Depends(require_role("admin"))]
    return [Depends(require_user)]


for _pkg in (components, platform_services):
    for _name, _router in _discover_routers(_pkg):
        app.include_router(_router, prefix=f"/api/v1/{_name}", dependencies=_access_for(_name))


@app.get("/health", tags=["root"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/alerts", tags=["root"])
def health_alerts() -> JSONResponse:
    """Is the alert worker running? 503 when it has not reported for a few minutes, so an uptime monitor can
    watch it. Kept apart from /health because that one is the deploy health check (the worker restarts after it)."""
    from app.db.session import SessionLocal
    from app.platform_services.alerts.service import engine_status

    try:
        with SessionLocal() as db:
            st = engine_status(db)
    except Exception:
        return JSONResponse({"status": "unknown"}, status_code=503)
    body = {"status": "ok" if st.alive else "stale", "age_s": st.age_s}
    return JSONResponse(body, status_code=200 if st.alive else 503)


class SpaStaticFiles(StaticFiles):
    """Serve the built frontend; unknown non-API paths fall back to index.html."""

    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404 or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


_dist = Path(settings.frontend_dist) if settings.frontend_dist else (
    Path(__file__).resolve().parents[2] / "frontend" / "dist"
)
if settings.serve_frontend and (_dist / "index.html").is_file():
    # Mounted last so every API route above wins.
    app.mount("/", SpaStaticFiles(directory=_dist, html=True), name="frontend")
