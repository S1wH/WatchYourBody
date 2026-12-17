"""Application settings, loaded from environment variables and an optional .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")


def _resolve_path(value: str | None, default: Path) -> Path:
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def _flag(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DB_PATH = _resolve_path(
    os.getenv("WYB_DB_PATH"),
    PROJECT_ROOT / "backend" / "data" / "watchyourbody.db",
)
FRONTEND_DIR = _resolve_path(
    os.getenv("WYB_FRONTEND_DIR"),
    PROJECT_ROOT / "frontend",
)
MAX_UPLOAD_BYTES = int(os.getenv("WYB_MAX_UPLOAD_MB", "15")) * 1024 * 1024

# Public origin used in e-mail verification links, e.g. https://user.pythonanywhere.com
PUBLIC_URL = os.getenv("WYB_PUBLIC_URL", "").rstrip("/")
SESSION_DAYS = int(os.getenv("WYB_SESSION_DAYS", "30"))
SECURE_COOKIES = os.getenv("WYB_SECURE_COOKIES", "").strip().lower() or None

# When set, new accounts must provide this code.
INVITE_CODE = os.getenv("WYB_INVITE_CODE", "")

# Comma-separated Host header allowlist. Empty means: derive from
# WYB_PUBLIC_URL (or localhost in development).
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("WYB_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]

# Trust X-Forwarded-* headers. Enable only behind your own reverse proxy.
TRUST_PROXY = _flag(os.getenv("WYB_TRUST_PROXY"), False)

# Serve /docs and /openapi.json outside development.
ENABLE_DOCS = _flag(os.getenv("WYB_ENABLE_DOCS"), False)

# Background PDF processing (Celery + Redis).
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
CELERY_TASK_ALWAYS_EAGER = _flag(os.getenv("CELERY_TASK_ALWAYS_EAGER"), False)
UPLOAD_DIR = _resolve_path(
    os.getenv("WYB_UPLOAD_DIR"),
    PROJECT_ROOT / "backend" / "data" / "uploads",
)

# Chat photos/videos are kept outside the static frontend.
CHAT_MEDIA_MAX_BYTES = int(os.getenv("WYB_CHAT_MEDIA_MB", "50")) * 1024 * 1024
CHAT_MEDIA_DIR = _resolve_path(
    os.getenv("WYB_CHAT_MEDIA_DIR"),
    UPLOAD_DIR.parent / "chat_media",
)

# ClamAV antivirus (clamd daemon).
CLAMAV_HOST = os.getenv("CLAMAV_HOST", "")
CLAMAV_PORT = int(os.getenv("CLAMAV_PORT", "3310"))
CLAMAV_TIMEOUT = int(os.getenv("CLAMAV_TIMEOUT", "20"))

# Show the verification link in API responses instead of sending e-mail.
# Useful locally; keep off in production.
DEV_MODE = _flag(os.getenv("WYB_DEV_MODE"), False)

# Optional: ensure this verified account has admin rights on startup.
ADMIN_EMAIL = os.getenv("WYB_ADMIN_EMAIL", "").strip().lower()

# Outgoing mail for e-mail verification.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
SMTP_STARTTLS = _flag(os.getenv("SMTP_STARTTLS"), True)
SMTP_SSL = _flag(os.getenv("SMTP_SSL"), False)

# Compressed SQLite backups (see scripts/backup_db.py).
BACKUP_DIR = _resolve_path(
    os.getenv("WYB_BACKUP_DIR"),
    DB_PATH.parent / "backups",
)
BACKUP_KEEP = int(os.getenv("WYB_BACKUP_KEEP", "7"))

# Web Push (VAPID). Generate with backend/scripts/generate_vapid_keys.py.
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY_PATH = _resolve_path(
    os.getenv("VAPID_PRIVATE_KEY_PATH"),
    PROJECT_ROOT / "backend" / "data" / "vapid_private.pem",
)
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:admin@example.com")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_TIMEOUT = int(os.getenv("DEEPSEEK_TIMEOUT", "45"))

TIMEZONE = os.getenv("WYB_TIMEZONE", "Europe/Moscow")
NOTIFICATIONS_ENABLED = _flag(os.getenv("WYB_NOTIFICATIONS_ENABLED"), True)
TRAINING_REMINDER_MINUTES = int(os.getenv("WYB_TRAINING_REMINDER_MINUTES", "60"))
