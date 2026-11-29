"""SMS and email sending behind one small interface.

Backends are chosen with SMS_BACKEND / EMAIL_BACKEND. "console" logs the message,
which is what development and tests use. To go live, add a class here that calls
a real provider (e.g. Sparrow SMS, Aakash SMS, SES) and register it in BACKENDS.
"""

from dataclasses import dataclass

import structlog

from app.config import get_settings

log = structlog.get_logger()


@dataclass
class Message:
    channel: str  # "sms" | "email"
    to: str
    body: str
    subject: str | None = None


class ConsoleBackend:
    # Tests read this list instead of parsing logs.
    outbox: list[Message] = []

    async def send(self, message: Message) -> None:
        self.outbox.append(message)
        log.info("message_sent", channel=message.channel, to=message.to, subject=message.subject, body=message.body)


console = ConsoleBackend()
BACKENDS = {"console": console}


async def send_sms(to: str, body: str) -> None:
    await BACKENDS[get_settings().sms_backend].send(Message("sms", to, body))


async def send_email(to: str, subject: str, body: str) -> None:
    await BACKENDS[get_settings().email_backend].send(Message("email", to, body, subject))


async def send_to_user(phone: str | None, email: str | None, subject: str, body: str) -> None:
    """Prefer SMS for phone-first users, fall back to email."""
    if phone:
        await send_sms(phone, f"{subject}: {body}"[:300])
    elif email:
        await send_email(email, subject, body)
