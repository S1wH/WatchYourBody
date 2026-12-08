"""Password hashing, sessions, cookies and OAuth helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from typing import Any
from urllib.parse import quote, urlencode

import httpx
from fastapi import HTTPException, Request, Response

from . import db
from .config import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    INVITE_CODE,
    PUBLIC_URL,
    SECURE_COOKIES,
    SESSION_DAYS,
    VK_CLIENT_ID,
    VK_CLIENT_SECRET,
)

SESSION_COOKIE = "wyb_session"
OAUTH_STATE_COOKIE = "wyb_oauth_state"
OAUTH_VERIFIER_COOKIE = "wyb_oauth_verifier"

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
VK_AUTH_URL = "https://id.vk.ru/authorize"
VK_TOKEN_URL = "https://id.vk.ru/oauth2/auth"
VK_USERINFO_URL = "https://id.vk.ru/oauth2/user_info"


class OAuthError(Exception):
    def __init__(self, code: str = "provider_error") -> None:
        super().__init__(code)
        self.code = code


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


# ---------------------------------------------------------------------------
# Sessions and cookies
# ---------------------------------------------------------------------------


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _cookie_secure(request: Request) -> bool:
    if SECURE_COOKIES:
        return SECURE_COOKIES in {"1", "true", "yes", "on"}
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


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    db.create_session(
        hash_token(token),
        user_id,
        int(time.time()) + SESSION_DAYS * 24 * 3600,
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


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": user["display_name"],
        "avatar_url": user["avatar_url"],
        "friend_code": user["friend_code"],
        "has_password": bool(user["password_hash"]),
    }


# ---------------------------------------------------------------------------
# OAuth
# ---------------------------------------------------------------------------


def provider_configured(provider: str) -> bool:
    if provider == "google":
        return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
    if provider == "vk":
        return bool(VK_CLIENT_ID)
    return False


def available_providers() -> dict[str, bool]:
    return {
        "email": True,
        "google": provider_configured("google"),
        "vk": provider_configured("vk"),
        "invite_required": bool(INVITE_CODE),
    }


def public_base_url(request: Request) -> str:
    return PUBLIC_URL or str(request.base_url).rstrip("/")


def oauth_redirect_uri(provider: str, request: Request) -> str:
    return f"{public_base_url(request)}/api/auth/oauth/{provider}/callback"


def make_verifier() -> str:
    return secrets.token_urlsafe(64)


def code_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_authorize_url(
    provider: str,
    redirect_uri: str,
    state: str,
    challenge: str | None = None,
) -> str:
    if provider == "google":
        params = {
            "client_id": GOOGLE_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "online",
            "prompt": "select_account",
        }
        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    params = {
        "response_type": "code",
        "client_id": VK_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge or "",
        "code_challenge_method": "S256",
        "scope": "email vkid.personal_info",
    }
    return f"{VK_AUTH_URL}?{urlencode(params)}"


def set_oauth_cookies(
    response: Response,
    request: Request,
    state: str,
    verifier: str | None,
) -> None:
    secure = _cookie_secure(request)
    response.set_cookie(
        OAUTH_STATE_COOKIE,
        state,
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )
    if verifier:
        response.set_cookie(
            OAUTH_VERIFIER_COOKIE,
            verifier,
            max_age=600,
            httponly=True,
            samesite="lax",
            secure=secure,
            path="/",
        )


def clear_oauth_cookies(response: Response) -> None:
    response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
    response.delete_cookie(OAUTH_VERIFIER_COOKIE, path="/")


def oauth_error_redirect(code: str) -> Response:
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url=f"/?auth_error={quote(code)}", status_code=303)


def _request_json(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            response = client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise OAuthError("provider_unavailable") from exc
    if response.status_code >= 400:
        raise OAuthError("provider_error")
    try:
        data = response.json()
    except ValueError as exc:
        raise OAuthError("provider_error") from exc
    if not isinstance(data, dict):
        raise OAuthError("provider_error")
    return data


def _google_profile(code: str, redirect_uri: str) -> dict[str, Any]:
    token = _request_json(
        "POST",
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    access_token = token.get("access_token")
    if not access_token:
        raise OAuthError()
    info = _request_json(
        "GET",
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    subject = info.get("sub")
    if not subject:
        raise OAuthError()
    email = info.get("email") if info.get("email_verified", True) else None
    return {
        "provider": "google",
        "subject": str(subject),
        "email": normalize_email(email) if email else None,
        "display_name": info.get("name"),
        "avatar_url": info.get("picture"),
    }


def _vk_profile(
    code: str,
    redirect_uri: str,
    verifier: str | None,
    device_id: str | None,
    state: str | None,
) -> dict[str, Any]:
    if not verifier:
        raise OAuthError("state_mismatch")
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "client_id": VK_CLIENT_ID,
        "device_id": device_id or "",
        "state": state or "",
    }
    if VK_CLIENT_SECRET:
        data["service_token"] = VK_CLIENT_SECRET
    token = _request_json("POST", VK_TOKEN_URL, data=data)
    access_token = token.get("access_token")
    if not access_token:
        raise OAuthError()
    info = _request_json(
        "POST",
        VK_USERINFO_URL,
        data={"client_id": VK_CLIENT_ID, "access_token": access_token},
    )
    user = info.get("user") or {}
    subject = user.get("user_id") or token.get("user_id")
    if not subject:
        raise OAuthError()
    name = " ".join(
        part for part in (user.get("first_name"), user.get("last_name")) if part
    ).strip()
    email = user.get("email")
    return {
        "provider": "vk",
        "subject": str(subject),
        "email": normalize_email(email) if email else None,
        "display_name": name or None,
        "avatar_url": user.get("avatar"),
    }


def fetch_oauth_profile(
    provider: str,
    *,
    code: str,
    redirect_uri: str,
    verifier: str | None = None,
    device_id: str | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    if provider == "google":
        return _google_profile(code, redirect_uri)
    if provider == "vk":
        return _vk_profile(code, redirect_uri, verifier, device_id, state)
    raise OAuthError("provider_error")
