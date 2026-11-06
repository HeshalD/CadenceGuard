import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Pump(Base):
    """A pump CadenceGuard knows about. `pump_id` is the same value as the InfluxDB `pump_id` tag, which is
    what ties this record to the pump's sensor data."""

    __tablename__ = "pumps"
    __table_args__ = (
        # Same rule the monitoring API applies to every pump_id it puts in a Flux query.
        CheckConstraint("pump_id ~ '^[A-Za-z0-9_-]{1,64}$'", name="pump_id_format"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )
    pump_id: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    site: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    # Retired pumps are deactivated, not deleted, so their rules and history stay understandable.
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
