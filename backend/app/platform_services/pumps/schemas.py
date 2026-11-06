import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

# The same rule the monitoring API and the database apply to every pump_id.
PUMP_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


def _blank_to_none(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


class PumpCreate(BaseModel):
    # Must equal the `pump_id` tag in InfluxDB: it is what links this record to the pump's sensor data.
    pump_id: str = Field(pattern=PUMP_ID_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    site: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)

    _clean = field_validator("site", "description")(_blank_to_none)


class PumpUpdate(BaseModel):
    """`pump_id` cannot be changed (it is the link to InfluxDB); delete and register again instead."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    site: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None

    _clean = field_validator("site", "description")(_blank_to_none)


class PumpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pump_id: str
    name: str
    site: str | None
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    rule_count: int = 0


class DiscoveredPump(BaseModel):
    """A pump that is sending data to InfluxDB but has not been registered here yet."""

    pump_id: str
    site: str | None
    nodes: list[str]
    last_seen: datetime | None
    is_simulated: bool
