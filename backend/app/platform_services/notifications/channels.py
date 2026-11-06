"""How a message physically leaves the system: email over SMTP, push through Expo.

Both sit behind tiny interfaces so the delivery logic can be tested with fakes, and so another provider
(AWS SES, Firebase) is a new class, not a rewrite. In-app notifications need no channel: the row is the message.
"""

from __future__ import annotations

import json
import logging
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from typing import Protocol

from app.core.config import Settings, get_settings

log = logging.getLogger(__name__)


class DeliveryError(Exception):
    """A send failed; the message says why and is stored on the notification (never contains secrets)."""


class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str) -> None: ...


class Pusher(Protocol):
    def send(self, tokens: list[str], title: str, body: str, data: dict[str, str]) -> list[str]:
        """Returns the tokens the push service says are no longer valid (so they can be forgotten)."""
        ...


class SmtpMailer:
    def __init__(self, settings: Settings | None = None) -> None:
        self.s = settings or get_settings()

    def send(self, to: str, subject: str, text: str) -> None:
        s = self.s
        sender = s.smtp_from or s.smtp_user
        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to
        msg["Subject"] = subject
        msg["Auto-Submitted"] = "auto-generated"  # keeps out-of-office replies from answering alerts
        msg.set_content(text)
        try:
            if s.smtp_starttls:
                smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
                smtp.ehlo()
                smtp.starttls(context=ssl.create_default_context())
            else:
                smtp = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=20, context=ssl.create_default_context())
            with smtp:
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
                smtp.send_message(msg, from_addr=parseaddr(sender)[1] or sender)
        except (smtplib.SMTPException, OSError) as e:
            # The exception type and the server's reply, with the password scrubbed in case a server echoes it.
            reply = str(e)
            secret = s.smtp_password.get_secret_value()
            if secret:
                reply = reply.replace(secret, "***")
            raise DeliveryError(f"email failed: {type(e).__name__}: {reply[:200]}") from None


class ExpoPusher:
    """Expo's push service: https://docs.expo.dev/push-notifications/sending-notifications/"""

    def __init__(self, settings: Settings | None = None) -> None:
        self.url = (settings or get_settings()).expo_push_url

    def send(self, tokens: list[str], title: str, body: str, data: dict[str, str]) -> list[str]:
        payload = [
            {"to": t, "title": title, "body": body, "data": data, "sound": "default", "priority": "high"}
            for t in tokens
        ]
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 (fixed https URL from settings)
                reply = json.loads(resp.read())
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise DeliveryError(f"push failed: {type(e).__name__}") from None
        dead: list[str] = []
        for token, ticket in zip(tokens, reply.get("data", []), strict=False):
            if ticket.get("status") == "error":
                if (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                    dead.append(token)
                else:
                    raise DeliveryError(f"push rejected: {str(ticket.get('message'))[:200]}")
        return dead


def display_sender(settings: Settings) -> str:
    name, addr = parseaddr(settings.smtp_from or settings.smtp_user)
    return formataddr((name or "CadenceGuard", addr)) if addr else ""
