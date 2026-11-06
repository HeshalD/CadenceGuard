"""The real email and push senders, with the network replaced by fakes (no database needed)."""

import json
import smtplib
import urllib.error

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.platform_services.notifications import channels
from app.platform_services.notifications.channels import DeliveryError, ExpoPusher, SmtpMailer

SECRET = "app-password-do-not-leak"


def settings(**over) -> Settings:
    base = dict(
        smtp_host="smtp.test", smtp_port=587, smtp_user="alerts@example.com",
        smtp_password=SecretStr(SECRET), smtp_from="CadenceGuard <alerts@example.com>", smtp_starttls=True,
    )  # fmt: skip
    base.update(over)
    return Settings(_env_file=None, **base)


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    fail_on: str | None = None

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.calls: list[str] = []
        self.sent = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.calls.append("quit")

    def ehlo(self):
        self.calls.append("ehlo")

    def starttls(self, context=None):
        self.calls.append("starttls")
        assert context is not None  # certificates are verified

    def login(self, user, password):
        self.calls.append(f"login:{user}")
        if FakeSMTP.fail_on == "login":
            raise smtplib.SMTPAuthenticationError(535, f"bad credentials for {password}".encode())
        self.password = password

    def send_message(self, msg, from_addr=None):
        self.calls.append("send")
        if FakeSMTP.fail_on == "send":
            raise smtplib.SMTPRecipientsRefused({})
        self.sent = (msg, from_addr)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch):
    FakeSMTP.instances.clear()
    FakeSMTP.fail_on = None
    monkeypatch.setattr(channels.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(channels.smtplib, "SMTP_SSL", FakeSMTP)


def test_email_goes_through_starttls_login_and_send() -> None:
    SmtpMailer(settings()).send("ops@example.com", "[CRITICAL] Pump stopped", "Body text")
    (smtp,) = FakeSMTP.instances
    assert smtp.calls == ["ehlo", "starttls", "login:alerts@example.com", "send", "quit"]
    assert (smtp.host, smtp.port) == ("smtp.test", 587) and smtp.password == SECRET
    msg, from_addr = smtp.sent
    assert msg["To"] == "ops@example.com" and msg["Subject"] == "[CRITICAL] Pump stopped"
    assert msg["From"] == "CadenceGuard <alerts@example.com>" and from_addr == "alerts@example.com"
    assert msg["Auto-Submitted"] == "auto-generated"
    assert "Body text" in msg.get_content()


def test_implicit_tls_is_used_when_starttls_is_off() -> None:
    SmtpMailer(settings(smtp_port=465, smtp_starttls=False)).send("a@b.co", "s", "b")
    (smtp,) = FakeSMTP.instances
    assert "starttls" not in smtp.calls and smtp.context is not None


def test_no_login_without_a_username() -> None:
    SmtpMailer(settings(smtp_user="", smtp_from="alerts@example.com")).send("a@b.co", "s", "b")
    assert not any(c.startswith("login") for c in FakeSMTP.instances[0].calls)


def test_a_rejected_login_fails_without_leaking_the_password() -> None:
    FakeSMTP.fail_on = "login"
    with pytest.raises(DeliveryError) as e:
        SmtpMailer(settings()).send("a@b.co", "s", "b")
    # SMTP servers can echo what they were sent; the stored error must never contain the password.
    assert "SMTPAuthenticationError" in str(e.value) and SECRET not in str(e.value) and "***" in str(e.value)


def test_a_refused_recipient_is_a_delivery_error() -> None:
    FakeSMTP.fail_on = "send"
    with pytest.raises(DeliveryError, match="email failed"):
        SmtpMailer(settings()).send("a@b.co", "s", "b")


def test_a_network_failure_is_a_delivery_error(monkeypatch) -> None:
    def boom(*a, **k):
        raise OSError("network down")

    monkeypatch.setattr(channels.smtplib, "SMTP", boom)
    with pytest.raises(DeliveryError, match="OSError"):
        SmtpMailer(settings()).send("a@b.co", "s", "b")


def test_email_is_enabled_only_when_configured() -> None:
    assert settings().email_enabled
    assert not settings(smtp_host="").email_enabled
    assert not settings(smtp_from="", smtp_user="").email_enabled


# ------------------------------------------------------------------ push


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def patch_expo(monkeypatch, reply=None, error=None):
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["url"], seen["body"], seen["headers"], seen["timeout"] = req.full_url, json.loads(req.data), dict(req.header_items()), timeout
        if error:
            raise error
        return FakeResponse(reply)

    monkeypatch.setattr(channels.urllib.request, "urlopen", fake_urlopen)
    return seen


def test_push_sends_one_message_per_device(monkeypatch) -> None:
    seen = patch_expo(monkeypatch, {"data": [{"status": "ok"}, {"status": "ok"}]})
    dead = ExpoPusher(settings()).send(["ExponentPushToken[a1]", "ExponentPushToken[b2]"], "Title", "Body", {"alertId": "x"})
    assert dead == []
    assert seen["url"] == "https://exp.host/--/api/v2/push/send" and seen["timeout"] == 15
    assert [m["to"] for m in seen["body"]] == ["ExponentPushToken[a1]", "ExponentPushToken[b2]"]
    assert seen["body"][0]["title"] == "Title" and seen["body"][0]["data"] == {"alertId": "x"}


def test_push_reports_devices_that_are_gone(monkeypatch) -> None:
    patch_expo(monkeypatch, {"data": [{"status": "ok"}, {"status": "error", "details": {"error": "DeviceNotRegistered"}}]})
    dead = ExpoPusher(settings()).send(["ExponentPushToken[ok]", "ExponentPushToken[gone]"], "t", "b", {})
    assert dead == ["ExponentPushToken[gone]"]


def test_push_rejection_for_another_reason_is_an_error(monkeypatch) -> None:
    patch_expo(monkeypatch, {"data": [{"status": "error", "message": "MessageTooBig", "details": {"error": "MessageTooBig"}}]})
    with pytest.raises(DeliveryError, match="MessageTooBig"):
        ExpoPusher(settings()).send(["ExponentPushToken[a1]"], "t", "b", {})


def test_push_network_failure_is_an_error(monkeypatch) -> None:
    patch_expo(monkeypatch, error=urllib.error.URLError("unreachable"))
    with pytest.raises(DeliveryError, match="push failed"):
        ExpoPusher(settings()).send(["ExponentPushToken[a1]"], "t", "b", {})


def test_push_garbage_reply_is_an_error(monkeypatch) -> None:
    def fake_urlopen(req, timeout=None):
        class R(FakeResponse):
            def read(self):
                return b"<html>bad gateway</html>"

        return R(None)

    monkeypatch.setattr(channels.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(DeliveryError):
        ExpoPusher(settings()).send(["ExponentPushToken[a1]"], "t", "b", {})
