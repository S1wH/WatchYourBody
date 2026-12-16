"""Outgoing notifications: MAX first, Telegram as a fallback."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from .. import db
from ..core.config import MAX_BOT_TOKEN, TELEGRAM_BOT_TOKEN

logger = logging.getLogger(__name__)

MAX_API = "https://platform-api2.max.ru"
TELEGRAM_API = "https://api.telegram.org"
EVENT_FLAGS = {
    "new_report": "notify_new_report",
    "inactivity": "notify_inactivity",
    "goals": "notify_goals",
    "training": "notify_training",
}


def _post(
    url: str,
    payload: dict,
    headers: dict[str, str] | None = None,
    timeout: int = 12,
) -> bool:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
    except (OSError, urllib.error.URLError, ValueError) as exc:
        logger.warning("Notification request failed: %s", exc)
        return False
    return True


def send_notification(provider: str, chat_id: str, text: str) -> bool:
    if provider == "max":
        if not MAX_BOT_TOKEN:
            logger.warning("MAX_BOT_TOKEN is empty; notification skipped")
            return False
        if chat_id.startswith("chat:"):
            params = {"chat_id": chat_id.removeprefix("chat:")}
        else:
            params = {"user_id": chat_id}
        url = f"{MAX_API}/messages?{urllib.parse.urlencode(params)}"
        return _post(url, {"text": text}, {"Authorization": MAX_BOT_TOKEN})

    if provider == "telegram":
        if not TELEGRAM_BOT_TOKEN:
            logger.warning("TELEGRAM_BOT_TOKEN is empty; notification skipped")
            return False
        return _post(
            f"{TELEGRAM_API}/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "disable_web_page_preview": True,
            },
        )

    return False


def notify_user(
    user_id: int,
    kind: str,
    text: str,
    dedupe_key: str | None = None,
) -> bool:
    user = db.get_user_by_id(user_id)
    if user is None:
        return False
    provider = user.get("notify_provider")
    chat_id = user.get("notify_chat_id")
    if provider not in {"max", "telegram"} or not chat_id:
        return False
    flag = EVENT_FLAGS.get(kind)
    if flag and not user.get(flag):
        return False
    if dedupe_key and not db.claim_notification(user_id, kind, dedupe_key):
        return False
    return send_notification(provider, chat_id, text)


def send_test_notification(user_id: int) -> bool:
    user = db.get_user_by_id(user_id)
    if user is None:
        return False
    provider = user.get("notify_provider")
    chat_id = user.get("notify_chat_id")
    if provider not in {"max", "telegram"} or not chat_id:
        return False
    return send_notification(
        provider,
        chat_id,
        "WatchYourBody: тестовое уведомление. Всё настроено ✅",
    )


def notify_new_report(uploader_id: int) -> None:
    uploader = db.get_user_by_id(uploader_id)
    if uploader is None:
        return
    name = uploader["display_name"]
    for friend in db.list_friends(uploader_id):
        notify_user(
            friend["id"],
            "new_report",
            f"{name} загрузил(а) новый отчёт InBody — посмотри прогресс.",
        )
