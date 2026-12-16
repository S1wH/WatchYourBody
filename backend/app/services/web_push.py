"""Web Push delivery (VAPID) for browser/PWA notifications."""

from __future__ import annotations

import json
import logging
from urllib.parse import urlsplit

from pywebpush import WebPushException, webpush

from .. import db
from ..core.config import (
    VAPID_PRIVATE_KEY_PATH,
    VAPID_PUBLIC_KEY,
    VAPID_SUBJECT,
)

logger = logging.getLogger(__name__)

_ALLOWED_SUFFIXES = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "notify.windows.com",
    "push.apple.com",
    "web.push.apple.com",
)


class PushEndpointError(ValueError):
    pass


def push_available() -> bool:
    return bool(VAPID_PUBLIC_KEY) and VAPID_PRIVATE_KEY_PATH.is_file()


def validate_endpoint(endpoint: str) -> None:
    if len(endpoint) > 2000:
        raise PushEndpointError("Слишком длинный адрес push-сервиса")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        raise PushEndpointError("Push-адрес должен быть HTTPS")
    host = parsed.hostname.lower()
    if not any(host == suffix or host.endswith("." + suffix) for suffix in _ALLOWED_SUFFIXES):
        raise PushEndpointError("Неизвестный push-сервис браузера")


def send_to_subscription(
    subscription: dict,
    title: str,
    body: str,
    url: str = "/",
) -> bool:
    if not push_available():
        return False
    endpoint = subscription["endpoint"]
    payload = json.dumps(
        {"title": title, "body": body, "url": url},
        ensure_ascii=False,
    )
    try:
        webpush(
            subscription_info={
                "endpoint": endpoint,
                "keys": {
                    "p256dh": subscription["p256dh"],
                    "auth": subscription["auth"],
                },
            },
            data=payload,
            vapid_private_key=str(VAPID_PRIVATE_KEY_PATH),
            vapid_claims={"sub": VAPID_SUBJECT},
            timeout=15,
            ttl=3600,
        )
    except WebPushException as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status in {404, 410}:
            db.delete_push_subscription_by_endpoint(endpoint)
        else:
            logger.warning("Web push failed (%s)", status)
        return False
    except Exception as exc:  # noqa: BLE001 - push must never break the caller
        logger.warning("Web push failed: %s", exc)
        return False
    db.touch_push_subscription(endpoint)
    return True


def send_to_user(user_id: int, title: str, body: str, url: str = "/") -> int:
    if not push_available():
        return 0
    sent = 0
    for subscription in db.list_push_subscriptions(user_id):
        if send_to_subscription(subscription, title, body, url):
            sent += 1
    return sent
