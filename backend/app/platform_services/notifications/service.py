"""Who is told about an alert, on which channel, and the delivery queue.

Policy (fixed by role, chosen by the project owner):
    admin, operator   in-app, email and mobile push, for every alert
    viewer            in-app only

`queue` only writes rows; `deliver_pending` sends them. Splitting the two keeps the alert engine fast and
means a broken mail server delays emails but never delays or loses an alert.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Alert, DeviceToken, Notification, User
from app.shared.accounts import utcnow

from .channels import DeliveryError, Mailer, Pusher

log = logging.getLogger(__name__)

CHANNELS_BY_ROLE: dict[str, tuple[str, ...]] = {
    "admin": ("in_app", "email", "push"),
    "operator": ("in_app", "email", "push"),
    "viewer": ("in_app",),
}
MAX_ATTEMPTS = 6
EMAILS_PER_HOUR = 20  # per person: a storm of alerts becomes at most this many emails
BATCH = 50


def _subject(alert: Alert, event: str) -> str:
    if event == "resolved":
        return f"[Resolved] {alert.title}"
    return f"[{alert.severity.upper()}] {alert.title}"


def _link(alert: Alert) -> str:
    return f"{get_settings().public_url.rstrip('/')}/alerts?alert={alert.id}"


def compose(alert: Alert, event: str) -> tuple[str, str]:
    """(subject, plain-text body) shared by email and push."""
    if event == "resolved":
        head = "This problem has cleared."
    else:
        head = f"Severity: {alert.severity}"
    when = alert.resolved_at if event == "resolved" and alert.resolved_at else alert.opened_at
    body = (
        f"{alert.title}\n\n{head}\n{alert.message}\n\n"
        f"Time: {when.strftime('%Y-%m-%d %H:%M')} UTC\n"
        f"Open it: {_link(alert)}\n"
    )
    return _subject(alert, event), body


# ---------------------------------------------------------------- queueing


def queue(db: Session, alert: Alert, event: str, now: datetime, *, quiet: bool = False) -> int:
    """Create the notification rows for one alert event; returns how many.

    `quiet` (a repeat of an alert that fired moments ago) keeps the in-app entry but skips email and push.
    A 'resolved' event only goes to people who were actually told about the alert being opened.
    """
    settings = get_settings()
    users = list(db.scalars(select(User).where(User.is_active.is_(True))))
    with_tokens = set(db.scalars(select(DeviceToken.user_id).distinct()))
    told: dict[uuid.UUID, set[str]] = {}
    if event == "resolved":
        for uid, ch in db.execute(
            select(Notification.user_id, Notification.channel).where(
                Notification.alert_id == alert.id,
                Notification.event == "opened",
                Notification.status.in_(("pending", "sent")),
            )
        ):
            told.setdefault(uid, set()).add(ch)

    made = 0
    for u in users:
        for channel in CHANNELS_BY_ROLE.get(u.role, ("in_app",)):
            if channel == "email" and not (settings.email_enabled and u.email):
                continue
            if channel == "push" and u.id not in with_tokens:
                continue
            if event == "resolved" and channel not in told.get(u.id, set()):
                continue
            row = Notification(user_id=u.id, alert_id=alert.id, channel=channel, event=event, next_attempt_at=now)
            if channel == "in_app":
                row.status, row.sent_at = "sent", now
            elif quiet:
                row.status, row.last_error = "skipped", "repeat within the cooldown"
            db.add(row)
            made += 1
    db.flush()
    return made


# ---------------------------------------------------------------- delivering


class _Skip(Exception):
    """Not an error: this message will never be sent (nobody to send it to, rate limit...)."""


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(60 * 2**attempts, 3600))


def deliver_pending(
    db: Session, mailer: Mailer | None, pusher: Pusher | None, now: datetime | None = None
) -> int:
    """Send due email and push notifications; returns how many were sent. Failures are retried later."""
    now = now or utcnow()
    rows = list(
        db.scalars(
            select(Notification)
            .where(
                Notification.status == "pending",
                Notification.channel != "in_app",
                Notification.next_attempt_at <= now,
            )
            .order_by(Notification.next_attempt_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    sent = 0
    for n in rows:
        alert = db.get(Alert, n.alert_id)
        user = db.get(User, n.user_id)
        if alert is None or user is None or not user.is_active:
            n.status, n.last_error = "skipped", "recipient or alert no longer exists"
            continue
        try:
            if n.channel == "email":
                _send_email(db, n, alert, user, mailer, now)
            else:
                _send_push(db, n, alert, pusher)
        except _Skip as s:
            n.status, n.last_error = "skipped", str(s)
            continue
        except DeliveryError as e:
            n.attempts += 1
            n.last_error = str(e)[:500]
            if n.attempts >= MAX_ATTEMPTS:
                n.status = "failed"
                log.error("giving up on %s notification %s: %s", n.channel, n.id, e)
            else:
                n.next_attempt_at = now + _backoff(n.attempts)
            continue
        n.status, n.sent_at, n.last_error = "sent", now, None
        n.attempts += 1
        sent += 1
    db.flush()
    return sent


def _send_email(db: Session, n: Notification, alert: Alert, user: User, mailer: Mailer | None, now: datetime) -> None:
    if mailer is None:
        raise _Skip("email is not configured")
    recent = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.channel == "email",
            Notification.status == "sent",
            Notification.sent_at > now - timedelta(hours=1),
        )
    )
    if (recent or 0) >= EMAILS_PER_HOUR:
        raise _Skip(f"more than {EMAILS_PER_HOUR} emails in the last hour; see the alerts page")
    subject, body = compose(alert, n.event)
    mailer.send(user.email, subject, body)


def _send_push(db: Session, n: Notification, alert: Alert, pusher: Pusher | None) -> None:
    if pusher is None:
        raise _Skip("push is not configured")
    tokens = list(db.scalars(select(DeviceToken.token).where(DeviceToken.user_id == n.user_id)))
    if not tokens:
        raise _Skip("no registered devices")
    subject, body = compose(alert, n.event)
    dead = pusher.send(tokens, subject, alert.message, {"alertId": str(alert.id), "event": n.event})
    if dead:
        db.query(DeviceToken).filter(DeviceToken.token.in_(dead)).delete(synchronize_session=False)
