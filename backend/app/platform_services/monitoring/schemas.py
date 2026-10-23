"""Response models for the monitoring API (mirrored in frontend/src/dashboard/api/types.ts)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

NodeState = Literal["online", "stale", "offline"]
Scalar = bool | int | float | str


class HealthOut(BaseModel):
    api: Literal["ok"] = "ok"
    influx_reachable: bool
    influx_authorized: bool | None
    pumps_bucket_readable: bool
    fused_bucket_readable: bool
    detail: str | None = None
    checked_at: datetime


class PumpOut(BaseModel):
    pump_id: str
    site: str | None
    is_simulated: bool
    nodes: list[str]
    last_seen: datetime | None


class PumpsOut(BaseModel):
    pumps: list[PumpOut]


class FieldsOut(BaseModel):
    measurement: str
    pump_id: str
    lookback: str
    fields: list[str]


class LatestValue(BaseModel):
    value: Scalar
    time: datetime
    age_s: float


class NodeLatest(BaseModel):
    node: str
    measurement: str
    last_seen: datetime | None
    age_s: float | None
    fields: dict[str, LatestValue]


class DerivedValue(BaseModel):
    value: float | None
    time: datetime | None
    age_s: float | None
    unit: str
    source: str
    note: str | None = None


class LatestOut(BaseModel):
    pump_id: str
    is_simulated: bool
    generated_at: datetime
    nodes: dict[str, NodeLatest]
    derived: dict[str, DerivedValue]


class NodeStatus(BaseModel):
    node: str
    measurement: str
    last_seen: datetime | None
    age_s: float | None
    state: NodeState
    messages_10m: int
    expected_10m: int


class StatusOut(BaseModel):
    pump_id: str
    is_simulated: bool
    generated_at: datetime
    overall: Literal["online", "degraded", "offline"]
    nodes: dict[str, NodeStatus]


class Point(BaseModel):
    t: datetime
    v: float


class SeriesOut(BaseModel):
    measurement: str
    pump_id: str
    start: datetime
    stop: datetime
    window: str
    window_s: int
    fields: list[str]
    series: dict[str, list[Point]]


class Gap(BaseModel):
    start: datetime
    end: datetime
    duration_s: float
    kind: Literal["between", "before_first", "since_last", "no_data"]


class RateBin(BaseModel):
    t: datetime
    count: int


class NodeQuality(BaseModel):
    node: str
    measurement: str
    received: int
    expected: int
    completeness_pct: float
    first_seen: datetime | None
    last_seen: datetime | None
    longest_gap: Gap | None
    gaps: list[Gap]
    gap_count: int
    rate: list[RateBin]


class FlagQuality(BaseModel):
    field: str
    sensor: str
    kind: Literal["valid", "calibrated"]
    reported: int
    true_count: int
    true_pct: float | None
    missing: int


class QualityOut(BaseModel):
    pump_id: str
    is_simulated: bool
    start: datetime
    stop: datetime
    cadence_s: int
    gap_threshold_s: int
    rate_bin_s: int
    expected_per_bin: float
    nodes: dict[str, NodeQuality]
    flags: list[FlagQuality]


class FusedField(BaseModel):
    name: str
    type: Literal["number", "bool", "string"]


class FusedFieldsOut(BaseModel):
    pump_id: str
    fields: list[FusedField]


class FusedLatestOut(BaseModel):
    pump_id: str
    generated_at: datetime
    data_sources: list[str]
    feature_versions: list[str]
    fields: dict[str, LatestValue]


class FieldMeta(BaseModel):
    family: str
    label: str
    unit: str
    description: str
    measurement: str
    axis: str | None = None
    derived: bool = False


class FamilyMeta(BaseModel):
    label: str
    measurement: str


class FeaturesMetaOut(BaseModel):
    families: dict[str, FamilyMeta]
    fields: dict[str, FieldMeta]
