"""The alert engine, notifications and alert API against a real throwaway PostgreSQL, with a fake InfluxDB.

Same safety rule as the other database tests: DATABASE_URL must name a database ending in _test.
"""

import math
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Alert,
    AlertRule,
    DeviceToken,
    Notification,
    Pump,
    SensorBaseline,
    User,
    WorkerHeartbeat,
)
from app.main import app
from app.platform_services.alerts import baseline, engine
from app.platform_services.alerts.sensors import SENSORS, fields_of
from app.platform_services.monitoring.influx import InfluxUnavailable
from app.platform_services.notifications import service as notif
from app.platform_services.notifications.channels import DeliveryError

# Fixtures and helpers shared with the sign-in tests.
from tests.test_auth_flow import ADMIN, auth, client, db, db_engine, login, make_user  # noqa: F401

DB_URL = os.environ.get("DATABASE_URL", "")
pytestmark = [
    pytest.mark.real_auth,
    pytest.mark.skipif(
        not (DB_URL.startswith("postgresql") and (make_url(DB_URL).database or "").endswith("_test")),
        reason="needs DATABASE_URL pointing at a throwaway PostgreSQL database whose name ends in _test",
    ),
]

T0 = datetime(2026, 11, 6, 12, 0, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------------ fakes


def readings(now, *, step=30, minutes=16, **over):
    """Healthy readings for all nine sensors ending at `now`. `over` maps a field to a constant, a callable
    of the reading index, or None (= no readings at all)."""
    base = {
        "accel_x_rms": 0.06, "accel_y_rms": 0.014, "accel_z_rms": 0.83, "current_rms_raw": 1298.0,
        "ae_cps": 244.0, "mic_spectral_centroid_hz": 1900.0, "temp_c": 21.3, "ph": 7.2,
        "turbidity_ntu": 66.0, "tds_raw": 198.0, "flow_pulses": 0.0,
    }  # fmt: skip
    data = {}
    for f in {x for s in SENSORS for x in s.all_fields}:
        if f in over:
            spec = over[f]
        elif f.endswith(("_valid", "_calibrated")):
            spec = 1.0
        else:
            spec = lambda i, b=base[f]: b * (1 + 0.01 * math.sin(i)) + 0.0007 * i  # noqa: E731
        if spec is None:
            data[f] = []
            continue
        age = over.get(f"{f}__age", 0)
        out = []
        for i in range(int(minutes * 60 / step)):
            t = now - timedelta(seconds=age + step * i)
            out.append((t, spec(i) if callable(spec) else spec))
        data[f] = sorted(out)
    return data


class FakeSource:
    """Stands in for InfluxDB. `make(now)` builds the readings visible at `now`."""

    def __init__(self, make=None):
        self.make = make or (lambda now: readings(now))
        self.now = T0
        self.down = False
        self.means_data: dict[str, list[float]] = {}
        self.means_calls = 0

    def recent(self, pump_id, measurement, fields, since):
        if self.down:
            raise InfluxUnavailable("InfluxDB is unreachable.")
        data = self.make(self.now)
        return {f: [(t, v) for t, v in data.get(f, []) if t >= since] for f in fields}

    def means(self, pump_id, measurement, fields, days):
        self.means_calls += 1
        return {f: list(self.means_data.get(f, [])) for f in fields}

    def last_seen(self, pump_id, measurement, fields):
        return T0 - timedelta(hours=1)


class FakeMailer:
    def __init__(self):
        self.sent: list[tuple[str, str, str]] = []
        self.fail = False

    def send(self, to, subject, text):
        if self.fail:
            raise DeliveryError("email failed: SMTPServerDisconnected")
        self.sent.append((to, subject, text))


class FakePusher:
    def __init__(self):
        self.sent = []
        self.dead: list[str] = []

    def send(self, tokens, title, body, data):
        self.sent.append((tokens, title, body, data))
        return [t for t in tokens if t in self.dead]


def cycle(db, src, minutes):
    """Run one engine cycle `minutes` after T0 and commit."""
    src.now = T0 + timedelta(minutes=minutes)
    r = engine.run_cycle(db, src, src.now)
    db.commit()
    return r


def add_pump(db, code="P1", name="Intake pump", active=True):
    p = Pump(pump_id=code, name=name, is_active=active)
    db.add(p)
    db.commit()
    return p


def add_user(db, role, email=None):
    return make_user(db, email=email or f"{role}@example.com", role=role, name=role.title())


def alerts(db, **where):
    stmt = select(Alert).order_by(Alert.opened_at)
    for k, v in where.items():
        stmt = stmt.where(getattr(Alert, k) == v)
    db.expire_all()
    return list(db.scalars(stmt))


def notes(db, **where):
    stmt = select(Notification)
    for k, v in where.items():
        stmt = stmt.where(getattr(Notification, k) == v)
    db.expire_all()
    return list(db.scalars(stmt))


@pytest.fixture(autouse=True)
def email_off_by_default(monkeypatch):
    """Tests must not depend on the developer's own .env (which may have real SMTP settings)."""
    monkeypatch.setattr(get_settings(), "smtp_host", "")


@pytest.fixture()
def email_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "smtp.test")
    monkeypatch.setattr(s, "smtp_from", "CadenceGuard <alerts@example.com>")
    return s


STUCK = {"temp_c": 21.3125}


# ------------------------------------------------------------------ the lifecycle


def test_a_healthy_pump_raises_nothing(db) -> None:
    add_pump(db)
    r = cycle(db, FakeSource(), 0)
    assert r.pumps == 1 and r.opened == 0 and alerts(db) == []


def test_a_stuck_sensor_opens_one_critical_alert(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    r = cycle(db, src, 0)
    (a,) = alerts(db)
    assert r.opened == 1
    assert (a.source, a.code, a.sensor, a.severity, a.status) == ("sensor", "sensor_stuck", "temperature", "critical", "open")
    assert "Intake pump" in a.title and "always 21.3 " in a.message and "15 minutes" in a.message


def test_the_same_problem_updates_one_alert_instead_of_raising_more(db) -> None:
    add_pump(db)
    add_user(db, "admin")
    src = FakeSource(lambda now: readings(now, **STUCK))
    for m in range(5):
        cycle(db, src, m)
    (a,) = alerts(db)
    assert a.occurrences == 5
    assert len(notes(db, event="opened")) == 1  # told once, not five times


def test_the_database_itself_refuses_a_second_open_alert_for_the_same_problem(db) -> None:
    add_pump(db)
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    (a,) = alerts(db)
    dup = Alert(
        pump_id=a.pump_id, source=a.source, code=a.code, dedupe_key=a.dedupe_key,
        severity="critical", title="x", message="x",
    )  # fmt: skip
    db.add(dup)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    # ...but a RESOLVED alert does not block a new one.
    a = alerts(db)[0]
    a.status = "resolved"
    db.commit()
    db.add(Alert(pump_id=a.pump_id, source="sensor", code=a.code, dedupe_key=a.dedupe_key,
                 severity="critical", title="again", message="x"))  # fmt: skip
    db.commit()


def test_an_alert_resolves_itself_after_three_clean_checks(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.make = lambda now: readings(now)  # the sensor starts moving again
    cycle(db, src, 1)
    cycle(db, src, 2)
    assert alerts(db)[0].status == "open"  # two clean checks are not enough
    r = cycle(db, src, 3)
    (a,) = alerts(db)
    assert r.resolved == 1 and a.status == "resolved" and a.resolved_reason == "auto" and a.resolved_by is None


def test_a_relapse_during_recovery_resets_the_count(db) -> None:
    add_pump(db)
    bad = lambda now: readings(now, **STUCK)  # noqa: E731
    good = lambda now: readings(now)  # noqa: E731
    src = FakeSource(bad)
    cycle(db, src, 0)
    src.make = good
    cycle(db, src, 1)
    cycle(db, src, 2)
    src.make = bad
    cycle(db, src, 3)
    src.make = good
    cycle(db, src, 4)
    cycle(db, src, 5)
    assert alerts(db)[0].status == "open"


def test_a_problem_that_comes_back_after_resolving_is_a_new_alert(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.make = lambda now: readings(now)
    for m in (1, 2, 3):
        cycle(db, src, m)
    src.make = lambda now: readings(now, **STUCK)
    cycle(db, src, 4)
    first, second = alerts(db)
    assert first.status == "resolved" and second.status == "open" and first.id != second.id


def test_an_acknowledged_alert_stays_acknowledged_while_the_problem_lasts(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    a = alerts(db)[0]
    a.status = "acknowledged"
    db.commit()
    cycle(db, src, 1)
    (a,) = alerts(db)
    assert a.status == "acknowledged" and a.occurrences == 2


def test_a_worsening_problem_raises_the_severity(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    a = alerts(db)[0]
    a.severity = "warning"
    db.commit()
    cycle(db, src, 1)
    assert alerts(db)[0].severity == "critical"


# ------------------------------------------------------------------ sensor failures end to end


def test_a_silent_sensor_is_reported_with_when_it_was_last_seen(db) -> None:
    add_pump(db)
    cycle(db, FakeSource(lambda now: readings(now, ph=None)), 0)
    (a,) = alerts(db)
    assert a.code == "sensor_silent" and a.sensor == "ph" and "Last reading: 2026-11-06 11:00 UTC" in a.message


def test_a_dead_esp32_is_one_alert(db) -> None:
    add_pump(db)
    gone = {f: None for f in fields_of("mech")}
    cycle(db, FakeSource(lambda now: readings(now, **gone)), 0)
    (a,) = alerts(db)
    assert a.code == "device_offline" and a.detail["node"] == "a1"


def test_an_abnormal_sensor_is_found_once_a_baseline_exists(db) -> None:
    pump = add_pump(db)
    db.add(SensorBaseline(pump_id=pump.id, field="temp_c", median=21.3, mad=0.2, samples=700, computed_at=T0))
    db.commit()
    cycle(db, FakeSource(lambda now: readings(now, temp_c=lambda i: 48.0 + 0.001 * i)), 0)
    (a,) = alerts(db)
    assert (a.code, a.sensor, a.severity) == ("sensor_abnormal", "temperature", "warning")


def test_a_pump_that_never_sent_anything_is_reported_offline(db) -> None:
    add_pump(db)
    none = {f: None for s in SENSORS for f in s.all_fields}
    cycle(db, FakeSource(lambda now: readings(now, **none)), 0)
    assert sorted(a.code for a in alerts(db)) == ["device_offline", "device_offline"]


# ------------------------------------------------------------------ when InfluxDB cannot be read


def test_unreachable_influx_raises_one_system_alert_and_not_a_flood(db) -> None:
    add_pump(db, "P1")
    add_pump(db, "P2", "Second")
    src = FakeSource()
    src.down = True
    r = cycle(db, src, 0)
    (a,) = alerts(db)
    assert r.errors and a.source == "system" and a.pump_id is None and a.severity == "critical"
    assert "paused" in a.message


def test_an_outage_neither_clears_nor_creates_sensor_alerts(db) -> None:
    add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.down = True
    for m in (1, 2, 3, 4):
        cycle(db, src, m)
    by_code = {a.code: a for a in alerts(db)}
    assert by_code["sensor_stuck"].status == "open"  # still open: not being able to look is not "all clear"
    assert by_code["data_source"].status == "open"
    assert len(by_code) == 2


def test_the_system_alert_clears_when_data_can_be_read_again(db) -> None:
    add_pump(db)
    src = FakeSource()
    src.down = True
    cycle(db, src, 0)
    src.down = False
    for m in (1, 2, 3):
        cycle(db, src, m)
    assert alerts(db, code="data_source")[0].status == "resolved"


def test_no_pumps_and_no_data_source_is_not_an_alert(db) -> None:
    src = FakeSource()
    src.down = True
    cycle(db, src, 0)
    assert alerts(db) == []


def test_deactivating_a_pump_clears_its_alerts(db) -> None:
    pump = add_pump(db)
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    pump.is_active = False
    db.commit()
    for m in (1, 2, 3):
        cycle(db, src, m)
    assert alerts(db)[0].status == "resolved"


# ------------------------------------------------------------------ alert rules


def add_rule(db, pump=None, **over):
    base = dict(name="Bearing too hot", measurement="mech", field="temp_c", op="gt", threshold=30.0,
                severity="warning", agg="last", window_s=300, for_s=0, cooldown_s=900)  # fmt: skip
    base.update(over)
    r = AlertRule(pump_id=pump.id if pump else None, **base)
    db.add(r)
    db.commit()
    return r


def test_a_rule_raises_an_alert_with_a_readable_message(db) -> None:
    pump = add_pump(db)
    add_rule(db, pump, threshold=20.0)
    cycle(db, FakeSource(), 0)
    (a,) = alerts(db)
    assert a.source == "rule" and a.code == "rule" and a.severity == "warning" and a.rule_id is not None
    assert a.title == "Bearing too hot on Intake pump" and "above the limit of 20" in a.message


def test_a_rule_that_is_not_violated_raises_nothing(db) -> None:
    add_rule(db, add_pump(db), threshold=90.0)
    cycle(db, FakeSource(), 0)
    assert alerts(db) == []


def test_a_global_rule_applies_to_every_pump_but_a_pump_rule_only_to_its_own(db) -> None:
    p1, p2 = add_pump(db, "P1", "One"), add_pump(db, "P2", "Two")
    add_rule(db, None, name="Global", threshold=20.0)
    add_rule(db, p2, name="Only two", field="ph", threshold=1.0)
    cycle(db, FakeSource(), 0)
    got = sorted((a.title) for a in alerts(db))
    assert got == ["Global on One", "Global on Two", "Only two on Two"]


def test_a_disabled_rule_does_not_fire_and_its_alert_clears(db) -> None:
    pump = add_pump(db)
    rule = add_rule(db, pump, threshold=20.0)
    src = FakeSource()
    cycle(db, src, 0)
    rule.is_enabled = False
    db.commit()
    for m in (1, 2, 3):
        cycle(db, src, m)
    assert alerts(db)[0].status == "resolved"


def test_a_deleted_rule_leaves_its_alert_to_clear(db) -> None:
    pump = add_pump(db)
    rule = add_rule(db, pump, threshold=20.0)
    src = FakeSource()
    cycle(db, src, 0)
    db.delete(rule)
    db.commit()
    assert alerts(db)[0].rule_id is None  # kept for history
    for m in (1, 2, 3):
        cycle(db, src, m)
    assert alerts(db)[0].status == "resolved"


def test_a_rule_hold_time_ignores_short_spikes(db) -> None:
    pump = add_pump(db)
    add_rule(db, pump, threshold=50.0, for_s=600, window_s=60)
    spike = lambda now: readings(now, temp_c=lambda i: 60.0 if i < 4 else 21.0)  # noqa: E731
    cycle(db, FakeSource(spike), 0)
    assert alerts(db) == []


# ------------------------------------------------------------------ who is told


def test_viewers_get_in_app_only_while_operators_and_admins_get_every_channel(db, email_on) -> None:
    pump = add_pump(db)
    admin, op, viewer = add_user(db, "admin"), add_user(db, "operator"), add_user(db, "viewer")
    for u in (admin, op, viewer):
        db.add(DeviceToken(user_id=u.id, token=f"ExponentPushToken[{u.role}-token]", platform="android"))
    db.commit()
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    got = {(db.get(User, n.user_id).role, n.channel) for n in notes(db)}
    assert got == {
        ("admin", "in_app"), ("admin", "email"), ("admin", "push"),
        ("operator", "in_app"), ("operator", "email"), ("operator", "push"),
        ("viewer", "in_app"),
    }  # fmt: skip


def test_no_email_rows_while_smtp_is_not_configured(db) -> None:
    add_pump(db)
    add_user(db, "admin")
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    assert {n.channel for n in notes(db)} == {"in_app"}


def test_no_push_rows_for_people_without_a_registered_phone(db) -> None:
    add_pump(db)
    add_user(db, "operator")
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    assert "push" not in {n.channel for n in notes(db)}


def test_deactivated_users_are_not_notified(db) -> None:
    add_pump(db)
    u = add_user(db, "admin")
    u.is_active = False
    db.commit()
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    assert notes(db) == []


def test_resolution_is_sent_only_to_people_who_were_told(db, email_on) -> None:
    add_pump(db)
    add_user(db, "admin")
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    late = add_user(db, "operator")  # joined after the alert opened
    src.make = lambda now: readings(now)
    for m in (1, 2, 3):
        cycle(db, src, m)
    resolved = notes(db, event="resolved")
    assert {n.user_id for n in resolved} and late.id not in {n.user_id for n in resolved}
    assert {n.channel for n in resolved} == {"in_app", "email"}


def test_a_repeat_inside_the_cooldown_stays_in_app_only(db, email_on) -> None:
    add_pump(db)
    add_user(db, "admin")
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.make = lambda now: readings(now)
    for m in (1, 2, 3):
        cycle(db, src, m)
    src.make = lambda now: readings(now, **STUCK)
    cycle(db, src, 4)  # 4 minutes after the first: inside the 15 minute cooldown
    second = alerts(db)[1]
    rows = {n.channel: n for n in notes(db, alert_id=second.id)}
    assert rows["in_app"].status == "sent" and rows["email"].status == "skipped"
    assert "cooldown" in rows["email"].last_error


def test_after_the_cooldown_a_recurrence_emails_again(db, email_on) -> None:
    add_pump(db)
    add_user(db, "admin")
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.make = lambda now: readings(now)
    for m in (1, 2, 3):
        cycle(db, src, m)
    src.make = lambda now: readings(now, **STUCK)
    cycle(db, src, 30)
    second = alerts(db)[1]
    assert {n.channel: n.status for n in notes(db, alert_id=second.id)} == {"in_app": "sent", "email": "pending"}


# ------------------------------------------------------------------ delivery


def pending_email_setup(db, email_on):
    if db.scalar(select(func.count()).select_from(Pump)) == 0:
        add_pump(db)
    if db.scalar(select(func.count()).select_from(User)) == 0:
        add_user(db, "admin")
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    return notes(db, channel="email", status="pending")[0]


def test_pending_email_is_sent_and_marked_sent(db, email_on) -> None:
    n = pending_email_setup(db, email_on)
    mailer = FakeMailer()
    assert notif.deliver_pending(db, mailer, None, T0) == 1
    db.commit()
    to, subject, body = mailer.sent[0]
    assert to == "admin@example.com" and subject.startswith("[CRITICAL] ") and "stuck" in subject
    assert "/alerts?alert=" in body
    db.refresh(n)
    assert n.status == "sent" and n.attempts == 1 and n.sent_at is not None


def test_a_failed_email_is_retried_later_with_growing_delay_then_given_up(db, email_on) -> None:
    n = pending_email_setup(db, email_on)
    mailer = FakeMailer()
    mailer.fail = True
    now = T0
    delays = []
    for _ in range(notif.MAX_ATTEMPTS):
        assert notif.deliver_pending(db, mailer, None, now) == 0
        db.commit()
        db.refresh(n)
        delays.append((n.next_attempt_at - now).total_seconds())
        now = n.next_attempt_at
    assert n.status == "failed" and n.attempts == notif.MAX_ATTEMPTS and "SMTP" in n.last_error
    assert delays[:3] == [120.0, 240.0, 480.0]


def test_a_notification_is_not_sent_before_its_retry_time(db, email_on) -> None:
    n = pending_email_setup(db, email_on)
    mailer = FakeMailer()
    mailer.fail = True
    notif.deliver_pending(db, mailer, None, T0)
    db.commit()
    mailer.fail = False
    assert notif.deliver_pending(db, mailer, None, T0 + timedelta(seconds=30)) == 0
    assert notif.deliver_pending(db, mailer, None, T0 + timedelta(minutes=10)) == 1


def test_a_sent_notification_is_never_sent_twice(db, email_on) -> None:
    pending_email_setup(db, email_on)
    mailer = FakeMailer()
    notif.deliver_pending(db, mailer, None, T0)
    db.commit()
    assert notif.deliver_pending(db, mailer, None, T0 + timedelta(minutes=5)) == 0
    assert len(mailer.sent) == 1


def test_email_is_rate_limited_per_person(db, email_on) -> None:
    pump = add_pump(db)
    admin = add_user(db, "admin")
    for i in range(notif.EMAILS_PER_HOUR):
        a = Alert(pump_id=pump.id, source="sensor", code="x", dedupe_key=f"k{i}", severity="info", title="t", message="m")
        db.add(a)
        db.flush()
        db.add(Notification(user_id=admin.id, alert_id=a.id, channel="email", event="opened", status="sent", sent_at=T0))
    db.commit()
    n = pending_email_setup(db, email_on)
    mailer = FakeMailer()
    assert notif.deliver_pending(db, mailer, None, T0 + timedelta(minutes=1)) == 0
    db.commit()
    db.refresh(n)
    assert n.status == "skipped" and "emails in the last hour" in n.last_error and mailer.sent == []


def test_email_without_a_configured_mailer_is_skipped_not_retried_forever(db, email_on) -> None:
    n = pending_email_setup(db, email_on)
    notif.deliver_pending(db, None, None, T0)
    db.commit()
    db.refresh(n)
    assert n.status == "skipped"


def test_push_goes_to_every_device_and_forgets_dead_ones(db) -> None:
    add_pump(db)
    op = add_user(db, "operator")
    db.add_all([
        DeviceToken(user_id=op.id, token="ExponentPushToken[live]", platform="ios"),
        DeviceToken(user_id=op.id, token="ExponentPushToken[dead]", platform="android"),
    ])  # fmt: skip
    db.commit()
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    pusher = FakePusher()
    pusher.dead = ["ExponentPushToken[dead]"]
    assert notif.deliver_pending(db, None, pusher, T0) == 1
    db.commit()
    tokens, title, body, data = pusher.sent[0]
    assert sorted(tokens) == ["ExponentPushToken[dead]", "ExponentPushToken[live]"] and title.startswith("[CRITICAL]")
    assert data["event"] == "opened"
    assert [t.token for t in db.scalars(select(DeviceToken))] == ["ExponentPushToken[live]"]


def test_in_app_notifications_are_never_in_the_delivery_queue(db) -> None:
    add_pump(db)
    add_user(db, "viewer")
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    assert notif.deliver_pending(db, FakeMailer(), FakePusher(), T0) == 0


# ------------------------------------------------------------------ baselines


def test_baselines_are_learned_once_there_is_enough_history(db) -> None:
    pump = add_pump(db)
    src = FakeSource()
    src.means_data = {"temp_c": [21.0 + 0.1 * (i % 5) for i in range(700)], "ph": [7.0] * 100}
    stored = baseline.refresh_baselines(db, src, T0, {})
    db.commit()
    rows = {b.field: b for b in db.scalars(select(SensorBaseline))}
    assert stored == 1 and set(rows) == {"temp_c"}  # pH has only 100 windows: not enough yet
    assert 21.0 <= rows["temp_c"].median <= 21.4 and rows["temp_c"].pump_id == pump.id


def test_fresh_baselines_are_not_recomputed_but_old_ones_are(db) -> None:
    add_pump(db)
    src = FakeSource()
    src.means_data = {"temp_c": [21.0 + 0.1 * (i % 5) for i in range(700)]}
    baseline.refresh_baselines(db, src, T0, {})
    db.commit()
    calls = src.means_calls
    baseline.refresh_baselines(db, src, T0 + timedelta(hours=2), {})
    assert src.means_calls == calls
    baseline.refresh_baselines(db, src, T0 + timedelta(hours=25), {})
    assert src.means_calls > calls


def test_a_pump_without_enough_history_is_not_queried_every_minute(db) -> None:
    add_pump(db)
    src = FakeSource()
    attempted: dict[str, datetime] = {}
    baseline.refresh_baselines(db, src, T0, attempted)
    first = src.means_calls
    baseline.refresh_baselines(db, src, T0 + timedelta(minutes=1), attempted)
    assert src.means_calls == first
    baseline.refresh_baselines(db, src, T0 + timedelta(hours=7), attempted)
    assert src.means_calls > first


# ------------------------------------------------------------------ the worker


def test_the_worker_cycle_runs_everything_and_records_a_heartbeat(db, db_engine) -> None:
    from app import alert_worker

    add_pump(db)
    add_user(db, "admin")
    summary = alert_worker.one_cycle(FakeSource(lambda now: readings(now, **STUCK)), None, None, {}, T0)
    assert "opened=1" in summary and "sent=0" in summary
    db.expire_all()
    hb = db.get(WorkerHeartbeat, "alerts")
    assert hb.beat_at == T0 and "opened=1" in hb.detail
    assert db.scalar(select(func.count()).select_from(Alert)) == 1


def test_one_failing_step_does_not_stop_the_others(db, monkeypatch) -> None:
    from app import alert_worker

    add_pump(db)
    monkeypatch.setattr(alert_worker.engine, "run_cycle", lambda *a, **k: 1 / 0)
    summary = alert_worker.one_cycle(FakeSource(), None, None, {}, T0)
    db.expire_all()
    assert "evaluation FAILED" in summary and "sent=0" in summary and db.get(WorkerHeartbeat, "alerts") is not None


# ------------------------------------------------------------------ the HTTP API


def as_role(db, role):
    make_user(db, email=f"{role}@example.com", role=role)
    c = TestClient(app, base_url="https://testserver")
    return c, auth(login(c, email=f"{role}@example.com"))


@pytest.fixture()
def raised(db):
    """A pump with one open critical sensor alert."""
    pump = add_pump(db)
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    return pump, alerts(db)[0]


def test_alert_endpoints_need_sign_in(client, raised) -> None:
    pump, alert = raised
    for method, url in [
        ("get", "/api/v1/alerts"), ("get", "/api/v1/alerts/summary"), ("get", f"/api/v1/alerts/{alert.id}"),
        ("post", f"/api/v1/alerts/{alert.id}/acknowledge"), ("get", "/api/v1/notifications"),
        ("get", f"/api/v1/alerts/pumps/{pump.id}/sensors"),
    ]:  # fmt: skip
        assert getattr(client, method)(url).status_code == 401, url


def test_anyone_signed_in_can_read_alerts(db, raised) -> None:
    c, h = as_role(db, "viewer")
    (a,) = c.get("/api/v1/alerts", headers=h).json()
    assert a["severity"] == "critical" and a["pump_code"] == "P1" and a["pump_name"] == "Intake pump"
    assert c.get("/api/v1/alerts/summary", headers=h).json() == {
        "critical": 1, "warning": 0, "info": 0, "total": 1, "unacknowledged": 1
    }


def test_viewers_cannot_acknowledge_or_resolve(db, raised) -> None:
    _, alert = raised
    c, h = as_role(db, "viewer")
    assert c.post(f"/api/v1/alerts/{alert.id}/acknowledge", headers=h).status_code == 403
    assert c.post(f"/api/v1/alerts/{alert.id}/resolve", headers=h).status_code == 403
    assert alerts(db)[0].status == "open"


def test_an_operator_can_acknowledge_and_it_is_audited(db, db_engine, raised) -> None:
    _, alert = raised
    c, h = as_role(db, "operator")
    r = c.post(f"/api/v1/alerts/{alert.id}/acknowledge", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "acknowledged" and body["acknowledged_by"] == "Test User"
    again = c.post(f"/api/v1/alerts/{alert.id}/acknowledge", headers=h)
    assert again.status_code == 200 and again.json()["acknowledged_at"] == body["acknowledged_at"]
    with db_engine.connect() as conn:
        assert conn.execute(text("select count(*) from audit_log where action='alert_acknowledged'")).scalar_one() == 1


def test_an_admin_can_resolve_and_the_people_told_are_told(db, raised) -> None:
    _, alert = raised
    c, h = as_role(db, "admin")
    r = c.post(f"/api/v1/alerts/{alert.id}/resolve", headers=h)
    assert r.status_code == 200 and r.json()["resolved_reason"] == "manual" and r.json()["resolved_by"] == "Test User"
    assert c.post(f"/api/v1/alerts/{alert.id}/resolve", headers=h).status_code == 409
    assert c.post(f"/api/v1/alerts/{alert.id}/acknowledge", headers=h).status_code == 409


def test_unknown_alert_is_404(db, raised) -> None:
    c, h = as_role(db, "operator")
    assert c.get(f"/api/v1/alerts/{uuid.uuid4()}", headers=h).status_code == 404
    assert c.post(f"/api/v1/alerts/{uuid.uuid4()}/acknowledge", headers=h).status_code == 404


def test_alerts_can_be_filtered_and_history_is_kept(db, raised) -> None:
    pump, alert = raised
    c, h = as_role(db, "admin")
    c.post(f"/api/v1/alerts/{alert.id}/resolve", headers=h)
    assert c.get("/api/v1/alerts", headers=h).json() == []  # default: active only
    assert len(c.get("/api/v1/alerts?status=resolved", headers=h).json()) == 1
    assert len(c.get("/api/v1/alerts?status=all", headers=h).json()) == 1
    assert c.get("/api/v1/alerts?status=bogus", headers=h).status_code == 422
    assert c.get(f"/api/v1/alerts?status=all&severity=warning", headers=h).json() == []
    assert len(c.get(f"/api/v1/alerts?status=all&pump_id={pump.id}", headers=h).json()) == 1


def test_most_severe_alerts_are_listed_first(db) -> None:
    pump = add_pump(db)
    add_rule(db, pump, name="Info rule", threshold=20.0, severity="info")
    cycle(db, FakeSource(lambda now: readings(now, ph=None)), 0)
    c, h = as_role(db, "viewer")
    assert [a["severity"] for a in c.get("/api/v1/alerts", headers=h).json()] == ["critical", "info"]


def test_the_sensor_health_panel_colours_each_sensor(db) -> None:
    pump = add_pump(db)
    add_rule(db, pump, name="Over", field="ph", threshold=1.0, severity="warning")
    cycle(db, FakeSource(lambda now: readings(now, temp_c=21.3125, mic_spectral_centroid_hz=None)), 0)
    c, h = as_role(db, "viewer")
    body = c.get(f"/api/v1/alerts/pumps/{pump.id}/sensors", headers=h).json()
    status = {s["key"]: s["status"] for s in body["sensors"]}
    assert len(status) == 9
    assert status["temperature"] == "critical" and status["mic"] == "critical"
    assert status["accelerometer"] == "ok" and status["flow"] == "ok"
    assert [o["title"] for o in body["other_alerts"]] == ["Over on Intake pump"]  # a rule is not a sensor fault
    assert body["engine"]["alive"] is False  # no worker heartbeat yet: the panel says so


def test_a_dead_device_turns_all_its_sensors_critical(db) -> None:
    pump = add_pump(db)
    gone = {f: None for f in fields_of("water")}
    cycle(db, FakeSource(lambda now: readings(now, **gone)), 0)
    c, h = as_role(db, "viewer")
    body = c.get(f"/api/v1/alerts/pumps/{pump.id}/sensors", headers=h).json()
    water = {s["key"]: s["status"] for s in body["sensors"] if s["node"] == "a2"}
    assert set(water.values()) == {"critical"} and len(water) == 4
    assert all(s["status"] == "ok" for s in body["sensors"] if s["node"] == "a1")
    assert body["other_alerts"] == []


def test_sensor_health_for_an_unknown_pump_is_404(db) -> None:
    c, h = as_role(db, "viewer")
    assert c.get(f"/api/v1/alerts/pumps/{uuid.uuid4()}/sensors", headers=h).status_code == 404


def test_health_alerts_reports_a_stale_or_missing_worker(db, client) -> None:
    assert client.get("/health/alerts").status_code == 503  # no heartbeat
    db.add(WorkerHeartbeat(name="alerts", beat_at=datetime.now(timezone.utc), detail="ok"))
    db.commit()
    r = client.get("/health/alerts")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    hb = db.get(WorkerHeartbeat, "alerts")
    hb.beat_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db.commit()
    assert client.get("/health/alerts").status_code == 503
    assert client.get("/health").status_code == 200  # the deploy health check is unaffected


# ------------------------------------------------------------------ the bell


def test_the_bell_shows_only_my_in_app_notifications(db) -> None:
    add_pump(db)
    c1, h1 = as_role(db, "viewer")
    c2, h2 = as_role(db, "operator")
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    assert c1.get("/api/v1/notifications/unread-count", headers=h1).json() == {"unread": 1}
    (n,) = c1.get("/api/v1/notifications", headers=h1).json()
    assert n["event"] == "opened" and n["alert"]["severity"] == "critical" and n["alert"]["pump_name"] == "Intake pump"
    # The viewer cannot mark the operator's notification read.
    other = c2.get("/api/v1/notifications", headers=h2).json()[0]["id"]
    c1.post("/api/v1/notifications/read", headers=h1, json={"ids": [other]})
    assert c2.get("/api/v1/notifications/unread-count", headers=h2).json() == {"unread": 1}


def test_marking_read_updates_the_count(db) -> None:
    add_pump(db)
    c, h = as_role(db, "viewer")
    src = FakeSource(lambda now: readings(now, **STUCK, ph=None))
    cycle(db, src, 0)
    items = c.get("/api/v1/notifications", headers=h).json()
    assert len(items) == 2
    assert c.post("/api/v1/notifications/read", headers=h, json={"ids": [items[0]["id"]]}).json() == {"unread": 1}
    assert c.get("/api/v1/notifications?unread_only=true", headers=h).json()[0]["id"] == items[1]["id"]
    assert c.post("/api/v1/notifications/read", headers=h, json={"all": True}).json() == {"unread": 0}


def test_a_resolved_alert_reaches_the_bell(db) -> None:
    add_pump(db)
    c, h = as_role(db, "viewer")
    src = FakeSource(lambda now: readings(now, **STUCK))
    cycle(db, src, 0)
    src.make = lambda now: readings(now)
    for m in (1, 2, 3):
        cycle(db, src, m)
    events = [n["event"] for n in c.get("/api/v1/notifications", headers=h).json()]
    assert sorted(events) == ["opened", "resolved"]


def test_devices_register_move_and_unregister(db) -> None:
    ca, ha = as_role(db, "operator")
    cb, hb = as_role(db, "admin")
    tok = "ExponentPushToken[abc123]"
    assert ca.post("/api/v1/notifications/devices", headers=ha, json={"token": tok, "platform": "ios"}).status_code == 204
    assert db.scalar(select(func.count()).select_from(DeviceToken)) == 1
    # The same phone signed in as someone else: the token moves, it is never shared.
    assert cb.post("/api/v1/notifications/devices", headers=hb, json={"token": tok, "platform": "ios"}).status_code == 204
    db.expire_all()
    assert db.scalar(select(DeviceToken.user_id)) == db.scalar(select(User.id).where(User.role == "admin"))
    # The previous user cannot remove it.
    assert ca.request("DELETE", "/api/v1/notifications/devices", headers=ha, json={"token": tok}).status_code == 204
    assert db.scalar(select(func.count()).select_from(DeviceToken)) == 1
    assert cb.request("DELETE", "/api/v1/notifications/devices", headers=hb, json={"token": tok}).status_code == 204
    assert db.scalar(select(func.count()).select_from(DeviceToken)) == 0


@pytest.mark.parametrize("body", [
    {"token": "not-a-token-at-all", "platform": "ios"},
    {"token": "ExponentPushToken[abc123]", "platform": "windows"},
    {"token": "ExponentPushToken[ab c]", "platform": "ios"},
])  # fmt: skip
def test_device_registration_is_validated(db, body) -> None:
    c, h = as_role(db, "operator")
    assert c.post("/api/v1/notifications/devices", headers=h, json=body).status_code == 422


def test_removing_a_user_removes_their_notifications_and_phones(db, db_engine) -> None:
    add_pump(db)
    u = add_user(db, "operator")
    db.add(DeviceToken(user_id=u.id, token="ExponentPushToken[x1234567]", platform="ios"))
    db.commit()
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    db.delete(u)
    db.commit()
    assert db.scalar(select(func.count()).select_from(Notification)) == 0
    assert db.scalar(select(func.count()).select_from(DeviceToken)) == 0


def test_deleting_a_pump_deletes_its_alerts(db) -> None:
    pump = add_pump(db)
    cycle(db, FakeSource(lambda now: readings(now, **STUCK)), 0)
    db.delete(pump)
    db.commit()
    assert alerts(db) == [] and notes(db) == []
