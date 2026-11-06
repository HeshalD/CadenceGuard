"""The alert worker: `python -m app.alert_worker`.

A separate process (systemd unit `cadenceguard-alerts`) so a slow InfluxDB query can never slow the API.
Every cycle it evaluates the sensors and rules, sends due notifications and records a heartbeat that
`/health/alerts` reads. A failure in one cycle is logged and the next cycle still runs.
"""

from __future__ import annotations

import logging
import signal
import time
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.models import WorkerHeartbeat
from app.db.session import SessionLocal
from app.platform_services.alerts import baseline, engine
from app.platform_services.alerts.source import DataSource, InfluxSource
from app.platform_services.notifications import service as notifications
from app.platform_services.notifications.channels import ExpoPusher, Mailer, Pusher, SmtpMailer
from app.shared.accounts import utcnow
from app.shared.influx_read import close_read_client, open_read_client

WORKER_NAME = "alerts"
log = logging.getLogger("app.alert_worker")
_stop = False


def beat(db, now: datetime, detail: str) -> None:
    stmt = insert(WorkerHeartbeat).values(name=WORKER_NAME, beat_at=now, detail=detail[:300])
    db.execute(stmt.on_conflict_do_update(index_elements=["name"], set_={"beat_at": now, "detail": detail[:300]}))


def one_cycle(
    source: DataSource,
    mailer: Mailer | None,
    pusher: Pusher | None,
    attempted: dict[str, datetime],
    now: datetime | None = None,
) -> str:
    """Everything one pass does, in one transaction per step, so a failing step never blocks the others."""
    now = now or utcnow()
    parts: list[str] = []

    with SessionLocal() as db:
        try:
            baseline.refresh_baselines(db, source, now, attempted)
            db.commit()
        except Exception:
            db.rollback()
            log.exception("baseline refresh failed")

    with SessionLocal() as db:
        try:
            r = engine.run_cycle(db, source, now)
            db.commit()
            parts.append(f"pumps={r.pumps} opened={r.opened} resolved={r.resolved} errors={len(r.errors)}")
        except Exception:
            db.rollback()
            log.exception("alert evaluation failed")
            parts.append("evaluation FAILED")

    with SessionLocal() as db:
        try:
            sent = notifications.deliver_pending(db, mailer, pusher, now)
            db.commit()
            parts.append(f"sent={sent}")
        except Exception:
            db.rollback()
            log.exception("notification delivery failed")
            parts.append("delivery FAILED")

    with SessionLocal() as db:
        beat(db, now, " ".join(parts))
        db.commit()
    return " ".join(parts)


def main() -> None:
    global _stop
    setup_logging()
    settings = get_settings()

    def _handle(signum, _frame):  # finish the current cycle, then exit
        global _stop
        _stop = True

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)

    open_read_client()
    source = InfluxSource()
    mailer: Mailer | None = SmtpMailer(settings) if settings.email_enabled else None
    pusher: Pusher = ExpoPusher(settings)
    attempted: dict[str, datetime] = {}
    log.info("alert worker started (cycle %ss, email %s)", settings.alert_cycle_s, "on" if mailer else "off")

    while not _stop:
        started = time.monotonic()
        try:
            log.info("cycle: %s", one_cycle(source, mailer, pusher, attempted))
        except Exception:  # even the heartbeat failed (database down): keep trying
            log.exception("cycle failed")
        # Sleep in small steps so SIGTERM is honoured quickly.
        deadline = started + settings.alert_cycle_s
        while not _stop and time.monotonic() < deadline:
            time.sleep(0.5)
    close_read_client()
    log.info("alert worker stopped")


if __name__ == "__main__":
    main()
