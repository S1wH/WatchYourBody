"""Application settings, loaded from environment variables and an optional .env file."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _resolve_path(value: str | None, default: Path) -> Path:
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


DB_PATH = _resolve_path(
    os.getenv("WYB_DB_PATH"),
    PROJECT_ROOT / "backend" / "data" / "watchyourbody.db",
)
FRONTEND_DIR = _resolve_path(
    os.getenv("WYB_FRONTEND_DIR"),
    PROJECT_ROOT / "frontend",
)
MAX_UPLOAD_BYTES = int(os.getenv("WYB_MAX_UPLOAD_MB", "15")) * 1024 * 1024

# When set, new accounts must provide this code. Keeps a public deployment
# limited to people you invite.
INVITE_CODE = os.getenv("WYB_INVITE_CODE", "")

# Public origin used to build OAuth redirect URLs, e.g. https://user.pythonanywhere.com
PUBLIC_URL = os.getenv("WYB_PUBLIC_URL", "").rstrip("/")
SESSION_DAYS = int(os.getenv("WYB_SESSION_DAYS", "30"))
SECURE_COOKIES = os.getenv("WYB_SECURE_COOKIES", "").strip().lower() or None

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
VK_CLIENT_ID = os.getenv("VK_CLIENT_ID", "")
VK_CLIENT_SECRET = os.getenv("VK_CLIENT_SECRET", "")
