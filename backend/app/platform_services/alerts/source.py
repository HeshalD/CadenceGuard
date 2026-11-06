"""Where the alert engine reads sensor data from: InfluxDB, directly (not through the fusion pipeline).

`DataSource` is the small interface the engine needs, so tests can use a fake. `InfluxSource` runs
read-only Flux through the same validated builders and typed errors as the monitoring API.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from app.core.config import get_settings
from app.platform_services.monitoring.flux import FUSED_MEASUREMENT, FluxQuery, _field_predicate
from app.platform_services.monitoring.influx import InfluxReader
from app.platform_services.monitoring.validation import validate_measurement, validate_name, validate_pump_id
from app.shared.influx_read import get_read_client

Series = list[tuple[datetime, float]]


class DataSource(Protocol):
    def recent(self, pump_id: str, measurement: str, fields: list[str], since: datetime) -> dict[str, Series]:
        """Raw readings per field from `since` until now, oldest first. Raises InfluxError."""

    def means(self, pump_id: str, measurement: str, fields: list[str], days: int) -> dict[str, list[float]]:
        """5-minute averages per field over the last `days` days. Raises InfluxError."""

    def last_seen(self, pump_id: str, measurement: str, fields: list[str]) -> datetime | None:
        """When any of the fields was last written (looking back 30 days), or None."""


def _bucket_for(measurement: str) -> str:
    s = get_settings()
    return s.influx_fused_bucket if measurement == FUSED_MEASUREMENT else s.influx_bucket


def _check_measurement(measurement: str) -> str:
    return measurement if measurement == FUSED_MEASUREMENT else validate_measurement(measurement)


def recent_query(pump_id: str, measurement: str, fields: list[str], since: datetime) -> FluxQuery:
    params: dict[str, Any] = {
        "bucket": validate_name(_bucket_for(measurement), "bucket"),
        "measurement": _check_measurement(measurement),
        "pump_id": validate_pump_id(pump_id),
        "start": since,
    }
    pred = _field_predicate(fields, params)
    return FluxQuery(
        "from(bucket: params.bucket)\n"
        "  |> range(start: params.start)\n"
        "  |> filter(fn: (r) => r._measurement == params.measurement"
        f" and r.pump_id == params.pump_id and {pred})\n"
        "  |> toFloat()\n"
        '  |> keep(columns: ["_time", "_value", "_field"])',
        params,
    )


def means_query(pump_id: str, measurement: str, fields: list[str], days: int) -> FluxQuery:
    params: dict[str, Any] = {
        "bucket": validate_name(_bucket_for(measurement), "bucket"),
        "measurement": _check_measurement(measurement),
        "pump_id": validate_pump_id(pump_id),
        "start": timedelta(days=-days),
        "every": timedelta(minutes=5),
    }
    pred = _field_predicate(fields, params)
    return FluxQuery(
        "from(bucket: params.bucket)\n"
        "  |> range(start: params.start)\n"
        "  |> filter(fn: (r) => r._measurement == params.measurement"
        f" and r.pump_id == params.pump_id and {pred})\n"
        "  |> toFloat()\n"
        '  |> group(columns: ["_field"])\n'
        "  |> aggregateWindow(every: params.every, fn: mean, createEmpty: false)\n"
        '  |> keep(columns: ["_time", "_value", "_field"])',
        params,
    )


def last_seen_query(pump_id: str, measurement: str, fields: list[str]) -> FluxQuery:
    params: dict[str, Any] = {
        "bucket": validate_name(_bucket_for(measurement), "bucket"),
        "measurement": _check_measurement(measurement),
        "pump_id": validate_pump_id(pump_id),
        "start": timedelta(days=-30),
    }
    pred = _field_predicate(fields, params)
    return FluxQuery(
        "from(bucket: params.bucket)\n"
        "  |> range(start: params.start)\n"
        "  |> filter(fn: (r) => r._measurement == params.measurement"
        f" and r.pump_id == params.pump_id and {pred})\n"
        "  |> last()\n"
        '  |> keep(columns: ["_time"])',
        params,
    )


def _as_utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


class InfluxSource:
    def __init__(self) -> None:
        self._reader = InfluxReader(get_read_client(), get_settings().influx_org)

    def ping(self) -> bool:
        return self._reader.ping()

    def recent(self, pump_id: str, measurement: str, fields: list[str], since: datetime) -> dict[str, Series]:
        out: dict[str, Series] = {f: [] for f in fields}
        rows = self._reader.query(recent_query(pump_id, measurement, fields, since))
        for r in rows:
            f = r.get("_field")
            if f in out and r.get("_value") is not None:
                out[f].append((_as_utc(r["_time"]), float(r["_value"])))
        for series in out.values():
            series.sort(key=lambda p: p[0])
        return out

    def means(self, pump_id: str, measurement: str, fields: list[str], days: int) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {f: [] for f in fields}
        for r in self._reader.query(means_query(pump_id, measurement, fields, days)):
            f = r.get("_field")
            if f in out and r.get("_value") is not None:
                out[f].append(float(r["_value"]))
        return out

    def last_seen(self, pump_id: str, measurement: str, fields: list[str]) -> datetime | None:
        rows = self._reader.query(last_seen_query(pump_id, measurement, fields))
        times = [_as_utc(r["_time"]) for r in rows if r.get("_time")]
        return max(times) if times else None
