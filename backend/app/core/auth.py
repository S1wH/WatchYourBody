"""Password hashing, sessions, cookies and e-mail verification helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, Request, Response

from .. import db
from .config import PUBLIC_URL, SECURE_COOKIES, SESSION_DAYS

SESSION_COOKIE = "wyb_session"
VERIFICATION_TTL_SECONDS = 24 * 3600
PASSWORD_RESET_TTL_SECONDS = 3600

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


# ---------------------------------------------------------------------------
# Passwords and input
# ---------------------------------------------------------------------------


def normalize_email(email: str) -> str:
    return email.strip().lower()


def valid_email(email: str) -> bool:
    return bool(_EMAIL_RE.match(email)) and len(email) <= 254


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        scheme, salt_hex, digest_hex = encoded.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_SCRYPT_DKLEN,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


# A real hash to compare against when the account does not exist, so a failed
# login takes roughly the same time either way (user-enumeration mitigation).
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(24))


def verify_password_or_dummy(password: str, encoded: str | None) -> bool:
    return verify_password(password, encoded or _DUMMY_PASSWORD_HASH)


# ---------------------------------------------------------------------------
# Sessions and cookies
# ---------------------------------------------------------------------------


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _cookie_secure(request: Request) -> bool:
    if SECURE_COOKIES:
        return SECURE_COOKIES in {"1", "true", "yes", "on"}
    if PUBLIC_URL.startswith("https://"):
        return True
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
    return request.url.scheme == "https" or forwarded == "https"


def set_session_cookie(response: Response, token: str, request: Request) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def create_session(
    user_id: int,
    ip: str | None = None,
    user_agent: str | None = None,
) -> str:
    token = secrets.token_urlsafe(32)
    db.create_session(
        hash_token(token),
        user_id,
        int(time.time()) + SESSION_DAYS * 24 * 3600,
        ip=ip,
        user_agent=user_agent,
    )
    return token


def session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


def get_current_user(request: Request) -> dict[str, Any]:
    token = session_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Требуется вход")
    user = db.get_user_by_session(hash_token(token))
    if user is None:
        raise HTTPException(status_code=401, detail="Сессия истекла, войдите снова")
    return user


def get_admin_user(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Нужны права администратора")
    return user


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": user["display_name"],
        "avatar_url": user["avatar_url"],
        "sex": user.get("sex"),
        "birth_date": user.get("birth_date"),
        "partner_id": user.get("partner_id"),
        "goal_weight_kg": user.get("goal_weight_kg"),
        "goal_body_fat_pct": user.get("goal_body_fat_pct"),
        "goal_muscle_mass_kg": user.get("goal_muscle_mass_kg"),
        "friend_code": user["friend_code"],
        "has_password": bool(user["password_hash"]),
        "email_verified": bool(user.get("email_verified", 1)),
        "is_admin": bool(user.get("is_admin", 0)),
    }


# ---------------------------------------------------------------------------
# E-mail verification
# ---------------------------------------------------------------------------


def _new_token(ttl_seconds: int) -> tuple[str, str, int]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token), int(time.time()) + ttl_seconds


def new_verification_token() -> tuple[str, str, int]:
    """Return (raw token, token hash, unix expiry)."""
    return _new_token(VERIFICATION_TTL_SECONDS)


def new_password_reset_token() -> tuple[str, str, int]:
    return _new_token(PASSWORD_RESET_TTL_SECONDS)


def public_base_url(request: Request) -> str:
    return PUBLIC_URL or str(request.base_url).rstrip("/")
