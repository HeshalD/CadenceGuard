"""Component B API: read-only views of the fused_features bucket. Mounted at /api/v1/b_fusion."""

from collections.abc import Callable
from functools import lru_cache
from typing import TypeVar

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.platform_services.monitoring.cache import TTLCache
from app.platform_services.monitoring.influx import InfluxError, InfluxReader
from app.platform_services.monitoring.validation import InvalidInput, validate_name, validate_pump_id
from app.shared.influx_read import get_read_client

from .schemas import TableOut, WindowOut
from .service import FusionService

router = APIRouter(tags=["b_fusion"])
T = TypeVar("T")


@lru_cache
def _service() -> FusionService:
    s = get_settings()
    return FusionService(InfluxReader(get_read_client(), s.influx_org), bucket=s.influx_fused_bucket)


@lru_cache
def _cache() -> TTLCache:
    return TTLCache(get_settings().monitoring_cache_ttl_s)


def _run(key: tuple, fn: Callable[[], T]) -> T:
    try:
        return _cache().get_or_set(key, fn)
    except InvalidInput as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except InfluxError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None


def _fv(value: str | None) -> str | None:
    return None if value in (None, "") else validate_name(value, "feature version")


@router.get("/health")
def health() -> dict[str, str]:
    return {"component": "b_fusion", "status": "ok"}


@router.get("/window", response_model=WindowOut)
def window(
    pump_id: str = Query(...),
    fv: str | None = Query(None, description="Feature version; defaults to the newest one written"),
    hours: int = Query(72, ge=1, le=168, description="Hours before the newest bin"),
) -> WindowOut:
    def compute() -> WindowOut:
        return _service().window(validate_pump_id(pump_id), _fv(fv), hours)

    return _run(("window", pump_id, fv, hours), compute)


@router.get("/table", response_model=TableOut)
def table(
    pump_id: str = Query(...),
    fv: str | None = Query(None),
    hours: int = Query(72, ge=1, le=168),
    limit: int = Query(30, ge=1, le=200),
) -> TableOut:
    def compute() -> TableOut:
        return _service().table(validate_pump_id(pump_id), _fv(fv), hours, limit)

    return _run(("table", pump_id, fv, hours, limit), compute)
