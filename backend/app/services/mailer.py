"""Outgoing e-mail (SMTP) used for address verification."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from ..core.config import (
    DEV_MODE,
    SMTP_FROM,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_SSL,
    SMTP_STARTTLS,
    SMTP_USERNAME,
)

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, text: str) -> bool:
    """Send a plain-text e-mail. Returns False when SMTP is unavailable."""
    if DEV_MODE:
        logger.info("DEV_MODE is on; e-mail %r to %s was not sent", subject, to)
        return False
    if not SMTP_HOST:
        logger.warning("SMTP is not configured; verification e-mail was not sent")
        return False

    sender = SMTP_FROM or SMTP_USERNAME
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)

    try:
        if SMTP_SSL:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as server:
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as server:
                if SMTP_STARTTLS:
                    server.starttls()
                if SMTP_USERNAME:
                    server.login(SMTP_USERNAME, SMTP_PASSWORD)
                server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("Could not send verification e-mail: %s", exc)
        return False
    return True


def send_verification_email(to: str, name: str, url: str) -> bool:
    subject = "Подтвердите почту в WatchYourBody"
    text = (
        f"Привет, {name}!\n\n"
        "Подтвердите почту, чтобы войти в WatchYourBody:\n"
        f"{url}\n\n"
        "Ссылка действует 24 часа. Если вы не регистрировались, просто проигнорируйте письмо.\n"
    )
    return send_email(to, subject, text)


def send_password_reset_email(to: str, name: str, url: str) -> bool:
    subject = "Сброс пароля в WatchYourBody"
    text = (
        f"Привет, {name}!\n\n"
        "Кто-то запросил сброс пароля в WatchYourBody. Если это были вы, откройте ссылку:\n"
        f"{url}\n\n"
        "Ссылка действует 1 час. Если вы не запрашивали сброс, просто проигнорируйте письмо.\n"
    )
    return send_email(to, subject, text)
