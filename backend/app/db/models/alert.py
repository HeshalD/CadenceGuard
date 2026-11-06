import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

STATUSES = ("open", "acknowledged", "resolved")
SOURCES = ("sensor", "rule", "system")
SEVERITIES = ("info", "warning", "critical")


class Alert(Base):
    """Something that needs attention. One *unresolved* alert exists per `dedupe_key`: if the same problem
    is seen again while it is open, the existing alert is updated (`occurrences`, `last_seen_at`) instead of
    a new one being raised. Once resolved, a recurrence is a new alert."""

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="status_valid"),
        CheckConstraint("source IN ('sensor', 'rule', 'system')", name="source_valid"),
        CheckConstraint("severity IN ('info', 'warning', 'critical')", name="severity_valid"),
        CheckConstraint(
            "resolved_reason IS NULL OR resolved_reason IN ('auto', 'manual')", name="resolved_reason_valid"
        ),
        # The deduplication guarantee, enforced by the database and not only by the engine.
        Index(
            "uq_alerts_open_dedupe_key",
            "dedupe_key",
            unique=True,
            postgresql_where=text("status <> 'resolved'"),
        ),
        Index("ix_alerts_status_opened_at", "status", "opened_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    # Null only for system alerts that belong to no pump (e.g. the data source being unreachable).
    pump_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pumps.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(10))
    # sensor_silent, sensor_stuck, sensor_impossible, sensor_invalid, sensor_abnormal, device_offline,
    # rule, data_source...
    code: Mapped[str] = mapped_column(String(40))
    sensor: Mapped[str | None] = mapped_column(String(40))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    value: Mapped[float | None] = mapped_column(Float)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(15), server_default="open")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    occurrences: Mapped[int] = mapped_column(Integer, server_default="1")
    # Consecutive clean checks; the engine resolves the alert once this reaches its limit.
    healthy_streak: Mapped[int] = mapped_column(Integer, server_default="0")
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_reason: Mapped[str | None] = mapped_column(String(10))
