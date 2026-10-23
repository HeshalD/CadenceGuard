"""Read-only monitoring API for the A1/A2 dashboard. Mounted at /api/v1/monitoring."""

import json
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.shared.influx_read import get_read_client

from .cache import TTLCache
from .influx import InfluxError, InfluxReader
from .schemas import (
    FeaturesMetaOut,
    FieldsOut,
    FusedFieldsOut,
    FusedLatestOut,
    HealthOut,
    LatestOut,
    PumpsOut,
    QualityOut,
    SeriesOut,
    StatusOut,
)
from .service import MonitoringService
from .validation import (
    InvalidInput,
    parse_range,
    parse_window,
    validate_fields,
    validate_measurement,
    validate_pump_id,
)

router = APIRouter(tags=["monitoring"])

META_PATH = Path(__file__).with_name("features_meta.json")
T = TypeVar("T")


@lru_cache
def _service() -> MonitoringService:
    s = get_settings()
    reader = InfluxReader(get_read_client(), s.influx_org)
    return MonitoringService(reader, bucket=s.influx_bucket, fused_bucket=s.influx_fused_bucket)


@lru_cache
def _cache() -> TTLCache:
    return TTLCache(get_settings().monitoring_cache_ttl_s)


def _run(key: tuple, fn: Callable[[], T]) -> T:
    """Validate, query (through the cache) and translate errors to HTTP."""
    try:
        return _cache().get_or_set(key, fn)
    except InvalidInput as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except InfluxError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    # Not cached: the connection indicator should reflect reality.
    return _service().health()


@router.get("/pumps", response_model=PumpsOut)
def pumps() -> PumpsOut:
    return _run(("pumps",), _service().pumps)


@router.get("/fields", response_model=FieldsOut)
def fields(measurement: str = Query(...), pump_id: str = Query(...)) -> FieldsOut:
    return _run(("fields", measurement, pump_id), lambda: _service().fields(measurement, pump_id))


@router.get("/latest", response_model=LatestOut)
def latest(pump_id: str = Query(...)) -> LatestOut:
    return _run(("latest", pump_id), lambda: _service().latest(validate_pump_id(pump_id)))


@router.get("/status", response_model=StatusOut)
def status(pump_id: str = Query(...)) -> StatusOut:
    return _run(("status", pump_id), lambda: _service().status(validate_pump_id(pump_id)))


@router.get("/series", response_model=SeriesOut)
def series(
    measurement: str = Query(..., description="mech or water"),
    pump_id: str = Query(...),
    fields: str = Query(..., description="Comma-separated, up to 8. Derived: vibration, conductivity."),
    start: str = Query("-1h", description="-15m, -1h, -6h, -24h or ISO-8601"),
    stop: str = Query("now"),
    window: str = Query("auto", description="auto or e.g. 30s, 5m, 1h"),
) -> SeriesOut:
    def compute() -> SeriesOut:
        m = validate_measurement(measurement)
        p = validate_pump_id(pump_id)
        f = validate_fields(fields)
        rng = parse_range(start, stop)
        return _service().series(m, p, f, rng, parse_window(window, rng.seconds))

    return _run(("series", measurement, pump_id, fields, start, stop, window), compute)


@router.get("/quality", response_model=QualityOut)
def quality(pump_id: str = Query(...), start: str = Query("-24h"), stop: str = Query("now")) -> QualityOut:
    def compute() -> QualityOut:
        return _service().quality(validate_pump_id(pump_id), parse_range(start, stop))

    return _run(("quality", pump_id, start, stop), compute)


@router.get("/fused/fields", response_model=FusedFieldsOut)
def fused_fields(pump_id: str = Query(...)) -> FusedFieldsOut:
    return _run(("fused_fields", pump_id), lambda: _service().fused_fields(validate_pump_id(pump_id)))


@router.get("/fused/latest", response_model=FusedLatestOut)
def fused_latest(pump_id: str = Query(...)) -> FusedLatestOut:
    return _run(("fused_latest", pump_id), lambda: _service().fused_latest(validate_pump_id(pump_id)))


@router.get("/fused/series", response_model=SeriesOut)
def fused_series(
    pump_id: str = Query(...),
    fields: str = Query(...),
    start: str = Query("-24h"),
    stop: str = Query("now"),
    window: str = Query("auto"),
) -> SeriesOut:
    def compute() -> SeriesOut:
        p = validate_pump_id(pump_id)
        f = validate_fields(fields)
        rng = parse_range(start, stop)
        return _service().fused_series(p, f, rng, parse_window(window, rng.seconds))

    return _run(("fused_series", pump_id, fields, start, stop, window), compute)


@lru_cache
def _features_meta() -> FeaturesMetaOut:
    return FeaturesMetaOut.model_validate(json.loads(META_PATH.read_text(encoding="utf-8")))


@router.get("/meta/features", response_model=FeaturesMetaOut)
def features_meta() -> FeaturesMetaOut:
    return _features_meta()
