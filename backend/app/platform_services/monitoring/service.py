"""Endpoint logic: run validated queries and shape the results.

Nothing here writes to InfluxDB, and nothing turns a missing value into 0.
"""

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from . import flux
from .derive import (
    CADENCE_S,
    EXPECTED_PER_10_MIN,
    GAP_THRESHOLD_S,
    auto_window,
    conductivity_from_tds,
    is_simulated,
    nice_step_at_least,
    node_state,
    vibration_magnitude,
    window_label,
)
from .influx import BucketNotReadable, InfluxError, InfluxReader
from .schemas import (
    DerivedValue,
    FieldsOut,
    FlagQuality,
    FusedField,
    FusedFieldsOut,
    FusedLatestOut,
    Gap,
    HealthOut,
    LatestOut,
    LatestValue,
    NodeLatest,
    NodeQuality,
    NodeStatus,
    Point,
    PumpOut,
    PumpsOut,
    QualityOut,
    RateBin,
    SeriesOut,
    StatusOut,
)
from .validation import MEASUREMENTS, NODES, TimeRange, validate_measurement, validate_pump_id

DERIVED_FIELDS = {"vibration": "mech", "conductivity": "water"}
MAX_LISTED_GAPS = 25


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _age(t: datetime | None, now: datetime) -> float | None:
    return None if t is None else max(0.0, (now - t).total_seconds())


def _clean_scalar(v: Any) -> Any:
    """Drop NaN/inf; they mean 'unavailable', not a number."""
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


class MonitoringService:
    def __init__(self, reader: InfluxReader, bucket: str, fused_bucket: str) -> None:
        self.reader = reader
        self.bucket = bucket
        self.fused_bucket = fused_bucket

    # ---- health / discovery -------------------------------------------------

    def health(self) -> HealthOut:
        reachable = self.reader.ping()
        out = HealthOut(
            influx_reachable=reachable,
            influx_authorized=None,
            pumps_bucket_readable=False,
            fused_bucket_readable=False,
            checked_at=_now(),
        )
        if not reachable:
            out.detail = "InfluxDB is unreachable."
            return out
        try:
            rows = self.reader.query(flux.buckets_query([self.bucket, self.fused_bucket]))
        except InfluxError as exc:
            out.influx_authorized = False
            out.detail = exc.message
            return out
        names = {r.get("name") for r in rows}
        out.influx_authorized = True
        out.pumps_bucket_readable = self.bucket in names
        out.fused_bucket_readable = self.fused_bucket in names
        if not out.pumps_bucket_readable:
            out.detail = f"Bucket '{self.bucket}' is not readable with this token."
        return out

    def pumps(self) -> PumpsOut:
        rows = self.reader.query(flux.pumps_query(self.bucket))
        acc: dict[str, dict[str, Any]] = {}
        for r in rows:
            pid = r.get("pump_id")
            if not pid:
                continue
            p = acc.setdefault(pid, {"site": r.get("site"), "nodes": set(), "last_seen": None})
            if r.get("node"):
                p["nodes"].add(r["node"])
            t = r.get("_time")
            if isinstance(t, datetime) and (p["last_seen"] is None or t > p["last_seen"]):
                p["last_seen"] = _as_utc(t)
                p["site"] = r.get("site") or p["site"]
        pumps = [
            PumpOut(
                pump_id=pid,
                site=p["site"],
                is_simulated=is_simulated(pid),
                nodes=sorted(p["nodes"]),
                last_seen=p["last_seen"],
            )
            for pid, p in acc.items()
        ]
        # real pumps first, then most recently seen
        pumps.sort(key=lambda p: (p.is_simulated, -(p.last_seen.timestamp() if p.last_seen else 0)))
        return PumpsOut(pumps=pumps)

    def fields(self, measurement: str, pump_id: str) -> FieldsOut:
        validate_measurement(measurement)
        validate_pump_id(pump_id)
        rows = self.reader.query(flux.field_keys_query(self.bucket, measurement, pump_id))
        names = sorted({str(r["_value"]) for r in rows if r.get("_value")})
        return FieldsOut(measurement=measurement, pump_id=pump_id, lookback="-24h", fields=names)

    # ---- latest / status ----------------------------------------------------

    def latest(self, pump_id: str) -> LatestOut:
        validate_pump_id(pump_id)
        now = _now()
        rows = self.reader.query(flux.latest_query(self.bucket, pump_id))
        nodes: dict[str, NodeLatest] = {
            node: NodeLatest(node=node, measurement=m, last_seen=None, age_s=None, fields={})
            for m, node in MEASUREMENTS.items()
        }
        for r in rows:
            m = r.get("_measurement")
            if m not in MEASUREMENTS:
                continue
            node = nodes[MEASUREMENTS[m]]
            name, t, v = r.get("_field"), r.get("_time"), _clean_scalar(r.get("_value"))
            if not name or not isinstance(t, datetime) or v is None:
                continue
            t = _as_utc(t)
            prev = node.fields.get(name)
            if prev is None or t > prev.time:  # several series per field if tags changed
                node.fields[name] = LatestValue(value=v, time=t, age_s=_age(t, now) or 0.0)
            if node.last_seen is None or t > node.last_seen:
                node.last_seen = t
        for node in nodes.values():
            node.age_s = _age(node.last_seen, now)
        return LatestOut(
            pump_id=pump_id,
            is_simulated=is_simulated(pump_id),
            generated_at=now,
            nodes=nodes,
            derived={
                "vibration": _derive_vibration(nodes["a1"], now),
                "conductivity": _derive_conductivity(nodes["a2"], now),
            },
        )

    def _message_times(self, measurement: str, pump_id: str, rng: TimeRange) -> list[datetime]:
        rows = self.reader.query(flux.message_times_query(self.bucket, measurement, pump_id, rng))
        times = {_as_utc(r["_time"]) for r in rows if isinstance(r.get("_time"), datetime)}
        return sorted(times)

    def status(self, pump_id: str) -> StatusOut:
        latest = self.latest(pump_id)
        now = latest.generated_at
        rng = TimeRange(now - timedelta(minutes=10), now)
        statuses: dict[str, NodeStatus] = {}
        for node, nl in latest.nodes.items():
            statuses[node] = NodeStatus(
                node=node,
                measurement=nl.measurement,
                last_seen=nl.last_seen,
                age_s=nl.age_s,
                state=node_state(nl.age_s),
                messages_10m=len(self._message_times(nl.measurement, pump_id, rng)),
                expected_10m=EXPECTED_PER_10_MIN,
            )
        states = {s.state for s in statuses.values()}
        overall: Literal["online", "degraded", "offline"] = (
            "online" if states == {"online"} else "offline" if states == {"offline"} else "degraded"
        )
        return StatusOut(
            pump_id=pump_id,
            is_simulated=latest.is_simulated,
            generated_at=now,
            overall=overall,
            nodes=statuses,
        )

    # ---- series -------------------------------------------------------------

    def series(
        self,
        measurement: str,
        pump_id: str,
        fields: list[str],
        rng: TimeRange,
        window_s: int | None,
    ) -> SeriesOut:
        validate_measurement(measurement)
        validate_pump_id(pump_id)
        every = window_s or auto_window(rng.seconds)
        stored = [f for f in fields if f not in DERIVED_FIELDS]
        want_conductivity = "conductivity" in fields and measurement == "water"
        if want_conductivity and "tds_ppm" not in stored:
            stored.append("tds_ppm")
        out: dict[str, list[Point]] = {f: [] for f in fields}

        if stored:
            rows = self.reader.query(
                flux.series_query(self.bucket, measurement, pump_id, stored[: flux.MAX_FIELDS], rng, every)
            )
            grouped = _points_by_field(rows)
            for f in fields:
                if f in grouped:
                    out[f] = grouped[f]
            if want_conductivity:
                # mean(tds) / k == mean(tds / k): scaling after averaging is exact
                out["conductivity"] = [
                    Point(t=p.t, v=c)
                    for p in grouped.get("tds_ppm", [])
                    if (c := conductivity_from_tds(p.v)) is not None
                ]
        if "vibration" in fields and measurement == "mech":
            rows = self.reader.query(flux.vibration_series_query(self.bucket, pump_id, rng, every))
            out["vibration"] = _points_by_field(rows).get("vibration", [])

        return SeriesOut(
            measurement=measurement,
            pump_id=pump_id,
            start=rng.start,
            stop=rng.stop,
            window=window_label(every),
            window_s=every,
            fields=fields,
            series=out,
        )

    # ---- data quality -------------------------------------------------------

    def quality(self, pump_id: str, rng: TimeRange) -> QualityOut:
        validate_pump_id(pump_id)
        bin_s = nice_step_at_least(rng.seconds / 120, minimum=60)
        nodes: dict[str, NodeQuality] = {}
        received_water = 0
        for node, measurement in NODES.items():
            times = self._message_times(measurement, pump_id, rng)
            if node == "a2":
                received_water = len(times)
            nodes[node] = summarise_messages(node, measurement, times, rng, bin_s)

        flags: list[FlagQuality] = []
        rows = self.reader.query(flux.flag_counts_query(self.bucket, pump_id, rng))
        counts = {r.get("_field"): (int(r.get("n") or 0), int(r.get("t") or 0)) for r in rows}
        for name in flux.WATER_FLAGS:
            sensor, kind = name.rsplit("_", 1)
            reported, true_count = counts.get(name, (0, 0))
            flags.append(
                FlagQuality(
                    field=name,
                    sensor=sensor,
                    kind=kind,  # type: ignore[arg-type]
                    reported=reported,
                    true_count=true_count,
                    true_pct=round(100 * true_count / reported, 1) if reported else None,
                    missing=max(0, received_water - reported),
                )
            )
        return QualityOut(
            pump_id=pump_id,
            is_simulated=is_simulated(pump_id),
            start=rng.start,
            stop=rng.stop,
            cadence_s=CADENCE_S,
            gap_threshold_s=GAP_THRESHOLD_S,
            rate_bin_s=bin_s,
            expected_per_bin=bin_s / CADENCE_S,
            nodes=nodes,
            flags=flags,
        )

    # ---- fused features (Component B) ---------------------------------------

    def _fused_rows(self, pump_id: str) -> list[dict[str, Any]]:
        validate_pump_id(pump_id)
        return self.reader.query(
            flux.fused_latest_query(self.fused_bucket, pump_id), bucket_label=self.fused_bucket
        )

    def fused_fields(self, pump_id: str) -> FusedFieldsOut:
        types: dict[str, str] = {}
        for r in self._fused_rows(pump_id):
            name, v = r.get("_field"), r.get("_value")
            if not name:
                continue
            kind = "bool" if isinstance(v, bool) else "number" if isinstance(v, (int, float)) else "string"
            types[name] = kind
        return FusedFieldsOut(
            pump_id=pump_id,
            fields=[FusedField(name=n, type=t) for n, t in sorted(types.items())],  # type: ignore[arg-type]
        )

    def fused_latest(self, pump_id: str) -> FusedLatestOut:
        now = _now()
        fields: dict[str, LatestValue] = {}
        sources: set[str] = set()
        versions: set[str] = set()
        for r in self._fused_rows(pump_id):
            name, t, v = r.get("_field"), r.get("_time"), _clean_scalar(r.get("_value"))
            if not name or not isinstance(t, datetime) or v is None:
                continue
            t = _as_utc(t)
            if r.get("data_source"):
                sources.add(str(r["data_source"]))
            if r.get("fv"):
                versions.add(str(r["fv"]))
            prev = fields.get(name)
            if prev is None or t > prev.time:
                fields[name] = LatestValue(value=v, time=t, age_s=_age(t, now) or 0.0)
        return FusedLatestOut(
            pump_id=pump_id,
            generated_at=now,
            data_sources=sorted(sources),
            feature_versions=sorted(versions),
            fields=fields,
        )

    def fused_series(self, pump_id: str, fields: list[str], rng: TimeRange, window_s: int | None) -> SeriesOut:
        validate_pump_id(pump_id)
        every = window_s or auto_window(rng.seconds)
        rows = self.reader.query(
            flux.series_query(
                self.fused_bucket, flux.FUSED_MEASUREMENT, pump_id, fields, rng, every, numeric_only=True
            ),
            bucket_label=self.fused_bucket,
        )
        grouped = _points_by_field(rows)
        return SeriesOut(
            measurement=flux.FUSED_MEASUREMENT,
            pump_id=pump_id,
            start=rng.start,
            stop=rng.stop,
            window=window_label(every),
            window_s=every,
            fields=fields,
            series={f: grouped.get(f, []) for f in fields},
        )


# ---- helpers (pure, unit-tested) ---------------------------------------------


def _points_by_field(rows: list[dict[str, Any]]) -> dict[str, list[Point]]:
    out: dict[str, list[Point]] = defaultdict(list)
    for r in rows:
        name, t, v = r.get("_field"), r.get("_time"), r.get("_value")
        if not name or not isinstance(t, datetime) or v is None or isinstance(v, bool):
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(fv):
            out[name].append(Point(t=_as_utc(t), v=fv))
    for pts in out.values():
        pts.sort(key=lambda p: p.t)
    return dict(out)


def _derive_vibration(a1: NodeLatest, now: datetime) -> DerivedValue:
    axes = [a1.fields.get(f) for f in flux.VIBRATION_AXES]
    base = {"unit": "g", "source": "sqrt(accel_x_std^2 + accel_y_std^2 + accel_z_std^2)"}
    if any(a is None for a in axes):
        return DerivedValue(value=None, time=None, age_s=None, note="An accelerometer axis is missing.", **base)
    times = {a.time for a in axes}  # type: ignore[union-attr]
    if len(times) != 1:
        return DerivedValue(
            value=None, time=None, age_s=None,
            note="Latest axis values come from different messages.", **base,
        )
    t = times.pop()
    value = vibration_magnitude(*(a.value for a in axes))  # type: ignore[union-attr]
    return DerivedValue(value=value, time=t, age_s=_age(t, now), **base)


def _derive_conductivity(a2: NodeLatest, now: datetime) -> DerivedValue:
    base = {"unit": "µS/cm", "source": "tds_ppm / 0.65 (derived from TDS)"}
    tds = a2.fields.get("tds_ppm")
    if tds is None:
        return DerivedValue(
            value=None, time=None, age_s=None, note="Needs calibrated TDS (tds_ppm).", **base
        )
    return DerivedValue(
        value=conductivity_from_tds(tds.value), time=tds.time, age_s=_age(tds.time, now), **base
    )


def summarise_messages(
    node: str, measurement: str, times: list[datetime], rng: TimeRange, bin_s: int
) -> NodeQuality:
    """Counts, gaps and a binned message rate for one node's message timestamps."""
    expected = max(1, int(rng.seconds // CADENCE_S))
    gaps: list[Gap] = []
    if not times:
        gaps.append(Gap(start=rng.start, end=rng.stop, duration_s=rng.seconds, kind="no_data"))
    else:
        lead = (times[0] - rng.start).total_seconds()
        if lead > GAP_THRESHOLD_S:
            gaps.append(Gap(start=rng.start, end=times[0], duration_s=lead, kind="before_first"))
        for a, b in zip(times, times[1:]):
            d = (b - a).total_seconds()
            if d > GAP_THRESHOLD_S:
                gaps.append(Gap(start=a, end=b, duration_s=d, kind="between"))
        tail = (rng.stop - times[-1]).total_seconds()
        if tail > GAP_THRESHOLD_S:
            gaps.append(Gap(start=times[-1], end=rng.stop, duration_s=tail, kind="since_last"))

    n_bins = max(1, math.ceil(rng.seconds / bin_s))
    counts = [0] * n_bins
    for t in times:
        i = int((t - rng.start).total_seconds() // bin_s)
        if 0 <= i < n_bins:
            counts[i] += 1
    rate = [RateBin(t=rng.start + timedelta(seconds=i * bin_s), count=c) for i, c in enumerate(counts)]

    by_size = sorted(gaps, key=lambda g: g.duration_s, reverse=True)
    return NodeQuality(
        node=node,
        measurement=measurement,
        received=len(times),
        expected=expected,
        completeness_pct=round(min(100.0, 100 * len(times) / expected), 1),
        first_seen=times[0] if times else None,
        last_seen=times[-1] if times else None,
        longest_gap=by_size[0] if by_size else None,
        gaps=by_size[:MAX_LISTED_GAPS],
        gap_count=len(gaps),
        rate=rate,
    )


__all__ = ["MonitoringService", "BucketNotReadable", "summarise_messages"]
