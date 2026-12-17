"""Outgoing notifications delivered through Web Push."""

from __future__ import annotations

import logging

from .. import db
from .web_push import send_to_user

logger = logging.getLogger(__name__)

EVENT_FLAGS = {
    "new_report": "notify_new_report",
    "inactivity": "notify_inactivity",
    "goals": "notify_goals",
    "training": "notify_training",
    "messages": "notify_messages",
}


def notify_user(
    user_id: int,
    kind: str,
    text: str,
    dedupe_key: str | None = None,
) -> bool:
    user = db.get_user_by_id(user_id)
    if user is None:
        return False
    flag = EVENT_FLAGS.get(kind)
    if flag and not user.get(flag):
        return False
    if dedupe_key and not db.claim_notification(user_id, kind, dedupe_key):
        return False
    return send_to_user(user_id, "WatchYourBody", text, "/") > 0


def send_test_notification(user_id: int) -> bool:
    return (
        send_to_user(
            user_id,
            "WatchYourBody",
            "Тестовое уведомление. Всё настроено ✅",
            "/",
        )
        > 0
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
