"""HTTP hardening middleware: headers, origin checks and body limits."""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import CHAT_MEDIA_MAX_BYTES, MAX_UPLOAD_BYTES, PUBLIC_URL

MAX_BODY_BYTES = max(MAX_UPLOAD_BYTES, CHAT_MEDIA_MAX_BYTES) + 2 * 1024 * 1024
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

CSP = (
    "default-src 'self'; "
    "base-uri 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'; "
    "img-src 'self' data:; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; "
    # 'self' does not reliably cover the ws:/wss: schemes, which the chat
    # WebSocket needs, so allow them explicitly.
    "connect-src 'self' ws: wss:; "
    "font-src 'self'; "
    "media-src 'self'; "
    "worker-src 'self'"
)


def is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
    return request.url.scheme == "https" or forwarded == "https"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        headers.setdefault(
            "Permissions-Policy",
            "camera=(self), microphone=(self), geolocation=()",
        )
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        headers.setdefault("Content-Security-Policy", CSP)
        if request.url.path.startswith("/api/") or request.url.path == "/":
            headers.setdefault("Cache-Control", "no-store")
        if is_https(request):
            headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000"
            )
        return response


class OriginGuardMiddleware(BaseHTTPMiddleware):
    """Defense in depth against CSRF on top of SameSite=Lax cookies."""

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is None:
                referer = request.headers.get("referer")
                if referer:
                    parts = urlsplit(referer)
                    origin = f"{parts.scheme}://{parts.netloc}"
            if origin:
                allowed = {str(request.base_url).rstrip("/")}
                if PUBLIC_URL:
                    allowed.add(PUBLIC_URL.rstrip("/"))
                if origin.rstrip("/") not in allowed:
                    return JSONResponse(
                        {"detail": "Запрос отклонён: недопустимый источник"},
                        status_code=403,
                    )
        return await call_next(request)


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """Caps request bodies, including chunked uploads without Content-Length."""

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length is not None:
            if isinstance(raw_length, bytes):
                raw_length = raw_length.decode("latin-1")
            raw_length = raw_length.strip()
            if raw_length:
                try:
                    length = int(raw_length)
                except ValueError:
                    await self._reject(send, 400, "Некорректный Content-Length")
                    return
                if length > self.max_bytes:
                    await self._reject(send, 413, "Слишком большой запрос")
                    return

        received = 0
        started = False

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge
            return message

        async def tracked_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLarge:
            if not started:
                await self._reject(send, 413, "Слишком большой запрос")

    @staticmethod
    async def _reject(send, status: int, detail: str) -> None:
        body = ('{"detail":"' + detail + '"}').encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
