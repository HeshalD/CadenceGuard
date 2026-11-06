"""Learning what 'normal' looks like for each sensor of each pump (used by the 'abnormal' check)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import Pump, SensorBaseline
from app.platform_services.monitoring.influx import InfluxError

from .health import compute_baseline
from .sensors import watched_fields
from .source import DataSource

log = logging.getLogger(__name__)

HISTORY_DAYS = 7
REFRESH_EVERY = timedelta(hours=24)
RETRY_EVERY = timedelta(hours=6)  # a new pump without enough history is re-tried now and then, not every minute


def refresh_baselines(
    db: Session, source: DataSource, now: datetime, attempted: dict[str, datetime]
) -> int:
    """Recompute baselines that are missing or older than a day; returns how many fields were stored.

    `attempted` (kept by the caller between cycles) stops a pump with too little history from being
    re-queried every minute.
    """
    stored = 0
    for pump in db.scalars(select(Pump).where(Pump.is_active.is_(True))):
        newest = db.scalar(select(func.max(SensorBaseline.computed_at)).where(SensorBaseline.pump_id == pump.id))
        if newest is not None and now - newest < REFRESH_EVERY:
            continue
        last_try = attempted.get(pump.pump_id)
        if last_try is not None and now - last_try < RETRY_EVERY:
            continue
        attempted[pump.pump_id] = now
        try:
            for measurement, fields in watched_fields().items():
                means = source.means(pump.pump_id, measurement, fields, HISTORY_DAYS)
                for fld, values in means.items():
                    result = compute_baseline(values)
                    if result is None:
                        continue
                    med, mad = result
                    db.execute(
                        delete(SensorBaseline).where(
                            SensorBaseline.pump_id == pump.id, SensorBaseline.field == fld
                        )
                    )
                    db.add(
                        SensorBaseline(
                            pump_id=pump.id, field=fld, median=med, mad=mad, samples=len(values), computed_at=now
                        )
                    )
                    stored += 1
        except InfluxError as e:
            log.warning("could not learn baselines for %s: %s", pump.pump_id, e.message)
    db.flush()
    return stored
