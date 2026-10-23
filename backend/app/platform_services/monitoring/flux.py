"""Flux query builders.

Every builder returns fixed query text plus a `params` dict. User-supplied
values only ever travel in `params` (bound by influxdb-client as Flux literals)
and are validated first. Field predicates are expanded as
`r._field == params.f0 or ...` (indexes only, never names) so the storage
engine can push the filter down instead of scanning every field.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from .validation import NAME_RE
from .validation import (
    MAX_FIELDS,
    TimeRange,
    validate_measurement,
    validate_name,
    validate_pump_id,
)

FUSED_MEASUREMENT = "fused_features"

# Fields that are almost always present in a message; a message counts as
# received if any of them is present (any single field may be omitted).
PROBE_FIELDS: dict[str, list[str]] = {
    "mech": [
        "temp_c", "accel_x_std", "accel_y_std", "accel_z_std",
        "ae_cps", "mic_spectral_centroid_hz", "current_rms_raw",
    ],
    "water": ["window_s", "samples", "ph_raw", "turbidity_raw", "tds_raw", "flow_pulses"],
}

WATER_FLAGS = [
    f"{sensor}_{kind}"
    for sensor in ("ph", "turbidity", "tds", "flow")
    for kind in ("valid", "calibrated")
]

VIBRATION_AXES = ["accel_x_std", "accel_y_std", "accel_z_std"]


def _literal(value: Any) -> str:
    """Render a validated value as a Flux literal (some servers ignore bound params)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds())
        return f"-{-seconds}s" if seconds < 0 else f"{seconds}s"
    if isinstance(value, str):
        if not NAME_RE.fullmatch(value):  # every string here is a validated name
            raise ValueError("refusing to render an unvalidated string into Flux")
        return f'"{value}"'
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_literal(v) for v in value) + "]"
    raise TypeError(f"unsupported Flux parameter type: {type(value).__name__}")


@dataclass(frozen=True)
class FluxQuery:
    """Fixed query text that reads `params.*`, plus the validated values for them."""

    text: str
    params: dict[str, Any] = field(default_factory=dict)

    def render(self) -> str:
        """Query ready to send: a `params = {...}` record is prepended to the text.

        Values are validated (strict name pattern / parsed times and durations)
        and rendered as literals here, so nothing user-supplied is ever spliced
        into the query body itself.
        """
        record = ", ".join(f"{k}: {_literal(v)}" for k, v in self.params.items())
        imports, _, body = _split_imports(self.text)
        return f"{imports}params = {{{record}}}\n{body}"


def _split_imports(text: str) -> tuple[str, str, str]:
    lines = text.split("\n")
    n = 0
    while n < len(lines) and lines[n].startswith("import "):
        n += 1
    imports = "".join(line + "\n" for line in lines[:n])
    return imports, "", "\n".join(lines[n:])


def _field_predicate(fields: list[str], params: dict[str, Any], prefix: str = "f") -> str:
    if not fields:
        raise ValueError("field list is empty")
    terms = []
    for i, name in enumerate(fields):
        validate_name(name, "field name")
        params[f"{prefix}{i}"] = name
        terms.append(f"r._field == params.{prefix}{i}")
    return "(" + " or ".join(terms) + ")"


def buckets_query(names: list[str]) -> FluxQuery:
    for n in names:
        validate_name(n, "bucket")
    return FluxQuery(
        'buckets()\n'
        '  |> filter(fn: (r) => contains(value: r.name, set: params.names))\n'
        '  |> keep(columns: ["name"])',
        {"names": list(names)},
    )


def pumps_query(bucket: str, lookback: timedelta = timedelta(days=30)) -> FluxQuery:
    # last() per series is a storage push-down: cheap even over 30 days.
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start)\n'
        '  |> filter(fn: (r) => r._measurement == "mech" or r._measurement == "water")\n'
        '  |> last()\n'
        '  |> keep(columns: ["_time", "site", "pump_id", "node"])',
        {"bucket": validate_name(bucket, "bucket"), "start": -lookback},
    )


def field_keys_query(
    bucket: str, measurement: str, pump_id: str, lookback: timedelta = timedelta(hours=24)
) -> FluxQuery:
    return FluxQuery(
        'import "influxdata/influxdb/schema"\n'
        'schema.fieldKeys(\n'
        '  bucket: params.bucket,\n'
        '  predicate: (r) => r._measurement == params.measurement and r.pump_id == params.pump_id,\n'
        '  start: params.start,\n'
        ')',
        {
            "bucket": validate_name(bucket, "bucket"),
            "measurement": validate_measurement(measurement),
            "pump_id": validate_pump_id(pump_id),
            "start": -lookback,
        },
    )


def latest_query(bucket: str, pump_id: str, lookback: timedelta = timedelta(days=30)) -> FluxQuery:
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start)\n'
        '  |> filter(fn: (r) => (r._measurement == "mech" or r._measurement == "water")'
        ' and r.pump_id == params.pump_id)\n'
        '  |> last()\n'
        '  |> keep(columns: ["_time", "_value", "_field", "_measurement", "node"])',
        {
            "bucket": validate_name(bucket, "bucket"),
            "pump_id": validate_pump_id(pump_id),
            "start": -lookback,
        },
    )


def message_times_query(bucket: str, measurement: str, pump_id: str, rng: TimeRange) -> FluxQuery:
    """Distinct message timestamps for one node over a range."""
    params: dict[str, Any] = {
        "bucket": validate_name(bucket, "bucket"),
        "measurement": validate_measurement(measurement),
        "pump_id": validate_pump_id(pump_id),
        "start": rng.start,
        "stop": rng.stop,
    }
    pred = _field_predicate(PROBE_FIELDS[measurement], params)
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start, stop: params.stop)\n'
        f'  |> filter(fn: (r) => r._measurement == params.measurement'
        f' and r.pump_id == params.pump_id and {pred})\n'
        '  |> keep(columns: ["_time"])\n'
        '  |> group()\n'
        '  |> unique(column: "_time")',
        params,
    )


def series_query(
    bucket: str,
    measurement: str,
    pump_id: str,
    fields: list[str],
    rng: TimeRange,
    every_s: int,
    numeric_only: bool = False,
) -> FluxQuery:
    """Windowed means per field. createEmpty: false keeps gaps as gaps.

    Booleans become 0/1 before averaging, so a flag's window value is the
    fraction of messages in which it was true.
    """
    if not 1 <= len(fields) <= MAX_FIELDS:
        raise ValueError(f"between 1 and {MAX_FIELDS} fields required")
    params: dict[str, Any] = {
        "bucket": validate_name(bucket, "bucket"),
        "measurement": measurement,
        "pump_id": validate_pump_id(pump_id),
        "start": rng.start,
        "stop": rng.stop,
        "every": timedelta(seconds=every_s),
    }
    if measurement != FUSED_MEASUREMENT:
        validate_measurement(measurement)
    pred = _field_predicate(fields, params)
    header = 'import "types"\n' if numeric_only else ""
    type_filter = (
        '  |> filter(fn: (r) => types.isType(v: r._value, type: "float")'
        ' or types.isType(v: r._value, type: "int")'
        ' or types.isType(v: r._value, type: "uint")'
        ' or types.isType(v: r._value, type: "bool"))\n'
        if numeric_only
        else ""
    )
    return FluxQuery(
        header
        + 'from(bucket: params.bucket)\n'
        '  |> range(start: params.start, stop: params.stop)\n'
        f'  |> filter(fn: (r) => r._measurement == params.measurement'
        f' and r.pump_id == params.pump_id and {pred})\n'
        + type_filter
        + '  |> toFloat()\n'
        '  |> group(columns: ["_field"])\n'
        '  |> aggregateWindow(every: params.every, fn: mean, createEmpty: false)\n'
        '  |> keep(columns: ["_time", "_value", "_field"])',
        params,
    )


def vibration_series_query(bucket: str, pump_id: str, rng: TimeRange, every_s: int) -> FluxQuery:
    """Per-message vibration magnitude, then windowed. Rows missing any axis are dropped."""
    params: dict[str, Any] = {
        "bucket": validate_name(bucket, "bucket"),
        "pump_id": validate_pump_id(pump_id),
        "start": rng.start,
        "stop": rng.stop,
        "every": timedelta(seconds=every_s),
    }
    pred = _field_predicate(VIBRATION_AXES, params)
    return FluxQuery(
        'import "math"\n'
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start, stop: params.stop)\n'
        f'  |> filter(fn: (r) => r._measurement == "mech" and r.pump_id == params.pump_id and {pred})\n'
        '  |> group(columns: ["_measurement", "pump_id"])\n'
        '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
        '  |> filter(fn: (r) => exists r.accel_x_std and exists r.accel_y_std and exists r.accel_z_std)\n'
        '  |> map(fn: (r) => ({\n'
        '      _time: r._time,\n'
        '      _field: "vibration",\n'
        '      _value: math.sqrt(x: r.accel_x_std * r.accel_x_std'
        ' + r.accel_y_std * r.accel_y_std + r.accel_z_std * r.accel_z_std),\n'
        '  }))\n'
        '  |> group(columns: ["_field"])\n'
        '  |> aggregateWindow(every: params.every, fn: mean, createEmpty: false)\n'
        '  |> keep(columns: ["_time", "_value", "_field"])',
        params,
    )


def flag_counts_query(bucket: str, pump_id: str, rng: TimeRange) -> FluxQuery:
    """Per water flag: how many messages reported it, and how many were true."""
    params: dict[str, Any] = {
        "bucket": validate_name(bucket, "bucket"),
        "pump_id": validate_pump_id(pump_id),
        "start": rng.start,
        "stop": rng.stop,
    }
    pred = _field_predicate(WATER_FLAGS, params)
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start, stop: params.stop)\n'
        f'  |> filter(fn: (r) => r._measurement == "water" and r.pump_id == params.pump_id and {pred})\n'
        '  |> group(columns: ["_field"])\n'
        '  |> reduce(\n'
        '      identity: {n: 0, t: 0},\n'
        '      fn: (r, accumulator) => ({n: accumulator.n + 1,'
        ' t: accumulator.t + (if r._value then 1 else 0)}),\n'
        '  )',
        params,
    )


def fused_latest_query(bucket: str, pump_id: str, lookback: timedelta = timedelta(days=7)) -> FluxQuery:
    """Latest value of every fused field; doubles as field discovery (with types)."""
    return FluxQuery(
        'from(bucket: params.bucket)\n'
        '  |> range(start: params.start)\n'
        '  |> filter(fn: (r) => r._measurement == params.measurement and r.pump_id == params.pump_id)\n'
        '  |> last()',
        {
            "bucket": validate_name(bucket, "bucket"),
            "measurement": FUSED_MEASUREMENT,
            "pump_id": validate_pump_id(pump_id),
            "start": -lookback,
        },
    )
