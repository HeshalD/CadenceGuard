import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SensorBaseline(Base):
    """What 'normal' looks like for one field of one pump: the median and the median absolute deviation of
    its 5-minute averages over the last 7 days. Recomputed nightly. Used to spot abnormal readings."""

    __tablename__ = "sensor_baselines"
    __table_args__ = (UniqueConstraint("pump_id", "field", name="one_per_pump_field"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pump_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pumps.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(64))
    median: Mapped[float] = mapped_column(Float)
    mad: Mapped[float] = mapped_column(Float)
    samples: Mapped[int] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
