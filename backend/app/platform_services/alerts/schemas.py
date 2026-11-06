import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Kind = Literal["threshold", "ml_score"]
Measurement = Literal["mech", "water", "fused_features"]
Operator = Literal["gt", "gte", "lt", "lte"]
Aggregation = Literal["last", "mean", "min", "max"]
Severity = Literal["info", "warning", "critical"]

FIELD_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


def _blank_to_none(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


class RuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    # null = the rule applies to every pump; otherwise the `id` of a registered pump.
    pump_id: uuid.UUID | None = None
    kind: Kind = "threshold"
    measurement: Measurement
    field: str = Field(pattern=FIELD_PATTERN)
    agg: Aggregation = "last"
    window_s: int = Field(default=300, ge=10, le=86_400)
    op: Operator
    threshold: float = Field(allow_inf_nan=False)
    severity: Severity = "warning"
    for_s: int = Field(default=0, ge=0, le=86_400)
    cooldown_s: int = Field(default=900, ge=0, le=604_800)
    is_enabled: bool = True

    _clean = field_validator("description")(_blank_to_none)


class RuleUpdate(BaseModel):
    """Only the fields sent are changed. `pump_id` may be set to null to make the rule global."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    pump_id: uuid.UUID | None = None
    kind: Kind | None = None
    measurement: Measurement | None = None
    field: str | None = Field(default=None, pattern=FIELD_PATTERN)
    agg: Aggregation | None = None
    window_s: int | None = Field(default=None, ge=10, le=86_400)
    op: Operator | None = None
    threshold: float | None = Field(default=None, allow_inf_nan=False)
    severity: Severity | None = None
    for_s: int | None = Field(default=None, ge=0, le=86_400)
    cooldown_s: int | None = Field(default=None, ge=0, le=604_800)
    is_enabled: bool | None = None

    _clean = field_validator("description")(_blank_to_none)


class RuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pump_id: uuid.UUID | None
    name: str
    description: str | None
    kind: str
    measurement: str
    field: str
    agg: str
    window_s: int
    op: str
    threshold: float
    severity: str
    for_s: int
    cooldown_s: int
    is_enabled: bool
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- raised alerts


class AlertOut(BaseModel):
    id: uuid.UUID
    pump_id: uuid.UUID | None
    pump_code: str | None  # the InfluxDB pump_id tag
    pump_name: str | None
    rule_id: uuid.UUID | None
    source: str
    code: str
    sensor: str | None
    severity: str
    title: str
    message: str
    value: float | None
    status: str
    opened_at: datetime
    last_seen_at: datetime
    occurrences: int
    acknowledged_at: datetime | None
    acknowledged_by: str | None  # a name, not an id
    resolved_at: datetime | None
    resolved_by: str | None
    resolved_reason: str | None


class AlertSummary(BaseModel):
    critical: int
    warning: int
    info: int
    total: int
    unacknowledged: int


class EngineStatus(BaseModel):
    alive: bool
    last_beat_at: datetime | None
    age_s: int | None
    detail: str | None


class SensorHealth(BaseModel):
    key: str
    label: str
    node: str
    unit: str
    status: str  # ok | info | warning | critical
    alerts: list[AlertOut]


class PumpSensorHealth(BaseModel):
    pump_id: uuid.UUID
    pump_code: str
    pump_name: str
    engine: EngineStatus
    sensors: list[SensorHealth]
    other_alerts: list[AlertOut]  # rule alerts and anything not tied to one sensor
