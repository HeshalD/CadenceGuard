"""Flux queries for Component B's output (measurement `fused_features`).

Built on the monitoring service's FluxQuery: every request value travels in
`params` and is validated first (pump_id / fv against the strict name pattern,
times as parsed datetimes), so nothing user-supplied is spliced into the text.
"""

from datetime import datetime, timedelta
from typing import Any

from app.platform_services.monitoring.flux import FluxQuery
from app.platform_services.monitoring.validation import validate_name, validate_pump_id

MEASUREMENT = "fused_features"
BIN = timedelta(minutes=5)
LOOKBACK = timedelta(days=30)

# What the live view charts. The feature table reads every field instead.
INDEX_FIELDS = ["water_aggression_index", "pump_stress_index"]
FLAG_FIELDS = [
    "wai_available",
    "psi_available",
    "calibrated_inputs",
    "baseline_available",
    "weather_available",
    "placeholder_pump_id",
]
SENSOR_FIELDS = [
    "turbidity",
    "conductivity",
    "tds",
    "pH",
    "vibration",
    "temperature",
    "current",
    "rainfall_mm",
    "humidity_mean_pct",
]
COUNT_FIELDS = ["n_msgs_mech", "n_msgs_water", "wai_components_used"]
VIEW_FIELDS = INDEX_FIELDS + FLAG_FIELDS + SENSOR_FIELDS + COUNT_FIELDS


def _series_filter(pump_id: str, fv: str | None, params: dict[str, Any]) -> str:
    params["measurement"] = MEASUREMENT
    params["pump_id"] = validate_pump_id(pump_id)
    pred = "r._measurement == params.measurement and r.pump_id == params.pump_id"
    if fv is not None:
        params["fv"] = validate_name(fv, "feature version")
        pred += " and r.fv == params.fv"
    return pred


def _field_predicate(fields: list[str], params: dict[str, Any]) -> str:
    terms = []
    for i, name in enumerate(fields):
        params[f"f{i}"] = validate_name(name, "field name")
        terms.append(f"r._field == params.f{i}")
    return "(" + " or ".join(terms) + ")"


def latest_query(bucket: str, pump_id: str) -> FluxQuery:
    """Newest point of every series and field: gives the feature versions, data sources
    and the newest bin per version (last() is a cheap storage push-down)."""
    params: dict[str, Any] = {"bucket": validate_name(bucket, "bucket"), "start": -LOOKBACK}
    pred = _series_filter(pump_id, None, params)
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start)\n'
        f'  |> filter(fn: (r) => {pred})\n'
        '  |> last()\n'
        '  |> keep(columns: ["_time", "_field", "fv", "data_source"])',
        params,
    )


def rows_query(
    bucket: str,
    pump_id: str,
    fv: str,
    start: datetime,
    stop: datetime,
    fields: list[str] | None = None,
    newest_first: int | None = None,
) -> FluxQuery:
    """One row per 5-minute bin, one column per field (pivoted per series).

    `fields=None` reads every field. `newest_first=n` keeps only the newest n rows.
    No group() before pivot(): a point mixes float and bool fields.
    """
    params: dict[str, Any] = {
        "bucket": validate_name(bucket, "bucket"),
        "start": start,
        "stop": stop,
    }
    pred = _series_filter(pump_id, fv, params)
    if fields:
        pred += " and " + _field_predicate(fields, params)
    tail = ""
    if newest_first is not None:
        params["n"] = int(newest_first)
        tail = '\n  |> sort(columns: ["_time"], desc: true)\n  |> limit(n: params.n)'
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start, stop: params.stop)\n'
        f'  |> filter(fn: (r) => {pred})\n'
        '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
        '  |> drop(columns: ["_start", "_stop", "_measurement"])' + tail,
        params,
    )
