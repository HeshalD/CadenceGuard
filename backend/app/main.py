import importlib
import pkgutil

from fastapi import APIRouter, FastAPI

from app import components, platform_services
from app.core.config import get_settings
from app.core.logging import setup_logging

setup_logging()
settings = get_settings()
app = FastAPI(title=settings.app_name)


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


for _pkg in (components, platform_services):
    for _name, _router in _discover_routers(_pkg):
        app.include_router(_router, prefix=f"/api/v1/{_name}")


@app.get("/health", tags=["root"])
def health() -> dict[str, str]:
    return {"status": "ok"}
