import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Allowed values. Keep in sync with the CHECK constraints below and with the API schemas.
KINDS = ("threshold", "ml_score")
MEASUREMENTS = ("mech", "water", "fused_features")
OPERATORS = ("gt", "gte", "lt", "lte")
AGGREGATIONS = ("last", "mean", "min", "max")
SEVERITIES = ("info", "warning", "critical")


class AlertRule(Base):
    """When to raise an alert: take `agg` of `field` (in `measurement`) over the last `window_s` seconds,
    compare it with `threshold` using `op`, and require it to hold for `for_s` seconds.

    Applies to one pump, or to every pump when `pump_id` is null. Rules are only *stored* here; evaluating
    them and raising alerts is the alert engine (roadmap R3).
    """

    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint("kind IN ('threshold', 'ml_score')", name="kind_valid"),
        CheckConstraint("measurement IN ('mech', 'water', 'fused_features')", name="measurement_valid"),
        CheckConstraint("op IN ('gt', 'gte', 'lt', 'lte')", name="op_valid"),
        CheckConstraint("agg IN ('last', 'mean', 'min', 'max')", name="agg_valid"),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="severity_valid"),
        CheckConstraint("window_s BETWEEN 10 AND 86400", name="window_range"),
        CheckConstraint("for_s BETWEEN 0 AND 86400", name="for_range"),
        CheckConstraint("cooldown_s BETWEEN 0 AND 604800", name="cooldown_range"),
        CheckConstraint("field ~ '^[A-Za-z0-9_-]{1,64}$'", name="field_format"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    # Null = applies to every pump. Deleting a pump deletes its own rules.
    pump_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pumps.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    # `ml_score` rules watch a model's output field; evaluated exactly like a threshold for now.
    kind: Mapped[str] = mapped_column(String(20), server_default="threshold")
    measurement: Mapped[str] = mapped_column(String(20))
    field: Mapped[str] = mapped_column(String(64))
    agg: Mapped[str] = mapped_column(String(10), server_default="last")
    window_s: Mapped[int] = mapped_column(Integer, server_default="300")
    op: Mapped[str] = mapped_column(String(5))
    threshold: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(10), server_default="warning")
    # The condition must hold this long before it counts (0 = immediately), to ignore brief spikes.
    for_s: Mapped[int] = mapped_column(Integer, server_default="0")
    # Minimum time between repeat notifications for the same rule and pump.
    cooldown_s: Mapped[int] = mapped_column(Integer, server_default="900")
    is_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
