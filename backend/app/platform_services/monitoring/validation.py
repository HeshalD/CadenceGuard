"""Validation for every user-supplied value that reaches a Flux query.

Values are checked here *and* passed to InfluxDB as bound `params.*` values,
never spliced into query text, so Flux injection is closed off twice.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RELATIVE_RE = re.compile(r"^-(\d{1,5})(s|m|h|d|w)$")
WINDOW_RE = re.compile(r"^(\d{1,5})(s|m|h|d)$")
UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86_400, "w": 604_800}

# measurement -> node that produces it
MEASUREMENTS: dict[str, str] = {"mech": "a1", "water": "a2"}
NODES: dict[str, str] = {node: m for m, node in MEASUREMENTS.items()}

MAX_FIELDS = 8
MAX_RANGE = timedelta(days=90)
MIN_WINDOW_S = 10
MAX_POINTS_PER_FIELD = 5_000


class InvalidInput(ValueError):
    """A request value failed validation. The message is safe to show to users."""


def validate_name(value: str | None, what: str) -> str:
    if value is None or not NAME_RE.fullmatch(value):
        raise InvalidInput(
            f"Invalid {what}: use 1-64 letters, digits, underscores or hyphens."
        )
    return value


def validate_pump_id(value: str | None) -> str:
    return validate_name(value, "pump_id")


def validate_measurement(value: str | None) -> str:
    if value not in MEASUREMENTS:
        raise InvalidInput(f"Invalid measurement: expected one of {sorted(MEASUREMENTS)}.")
    return value


def validate_fields(raw: str | None, max_fields: int = MAX_FIELDS) -> list[str]:
    """Parse "a,b,c" into a de-duplicated, validated list of field names."""
    if not raw:
        raise InvalidInput("At least one field is required.")
    fields: list[str] = []
    for part in raw.split(","):
        name = validate_name(part.strip(), "field name")
        if name not in fields:
            fields.append(name)
    if len(fields) > max_fields:
        raise InvalidInput(f"At most {max_fields} fields per request.")
    return fields


def parse_duration(value: str) -> timedelta:
    m = RELATIVE_RE.fullmatch(value)
    if not m:
        raise InvalidInput(f"Invalid relative time {value!r}: expected e.g. -15m, -6h, -7d.")
    return timedelta(seconds=int(m.group(1)) * UNIT_SECONDS[m.group(2)])


def parse_time(value: str, now: datetime) -> datetime:
    """Accept `now`, a relative offset like -6h, or an ISO-8601 timestamp."""
    if value == "now":
        return now
    if value.startswith("-"):
        return now - parse_duration(value)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidInput(
            f"Invalid time {value!r}: use now, a relative offset (-1h) or ISO-8601."
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class TimeRange:
    start: datetime
    stop: datetime

    @property
    def seconds(self) -> float:
        return (self.stop - self.start).total_seconds()


def parse_range(start: str | None, stop: str | None, now: datetime | None = None) -> TimeRange:
    now = now or datetime.now(timezone.utc)
    rng = TimeRange(parse_time(start or "-1h", now), parse_time(stop or "now", now))
    if rng.start >= rng.stop:
        raise InvalidInput("start must be before stop.")
    if rng.stop - rng.start > MAX_RANGE:
        raise InvalidInput("Time range is limited to 90 days.")
    return rng


def parse_window(value: str | None, range_seconds: float) -> int | None:
    """Return the aggregation window in seconds, or None for "auto"."""
    if value in (None, "", "auto"):
        return None
    m = WINDOW_RE.fullmatch(value)
    if not m:
        raise InvalidInput("Invalid window: use auto or e.g. 30s, 5m, 1h.")
    seconds = int(m.group(1)) * UNIT_SECONDS[m.group(2)]
    if seconds < MIN_WINDOW_S:
        raise InvalidInput(f"Window must be at least {MIN_WINDOW_S}s.")
    if range_seconds / seconds > MAX_POINTS_PER_FIELD:
        raise InvalidInput("Window too small for this range; use a larger window or auto.")
    return seconds
