"""FastAPI entry point: API + static frontend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api.admin import router as admin_router
from .api.ai import router as ai_router
from .api.auth import router as auth_router
from .api.chat import router as chat_router
from .api.friends import router as friends_router
from .api.measurements import health, router
from .api.profile import router as profile_router
from .core.config import (
    ADMIN_EMAIL,
    ALLOWED_HOSTS,
    DEV_MODE,
    ENABLE_DOCS,
    FRONTEND_DIR,
    INVITE_CODE,
    PUBLIC_URL,
    SMTP_HOST,
    SMTP_PORT,
)
from .core.middleware import (
    BodySizeLimitMiddleware,
    OriginGuardMiddleware,
    SecurityHeadersMiddleware,
)
from .db import get_user_by_email, init_db, set_admin
from .services.chat_realtime import start_realtime, stop_realtime
from .services.reminders import start_reminders, stop_reminders

logging.getLogger("pdfminer").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)


def _allowed_hosts() -> list[str]:
    if ALLOWED_HOSTS:
        return ALLOWED_HOSTS
    if DEV_MODE:
        return ["*"]
    hosts = ["localhost", "127.0.0.1", "testserver"]
    if PUBLIC_URL:
        host = urlsplit(PUBLIC_URL).hostname
        if host:
            hosts.insert(0, host)
    return hosts


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if ADMIN_EMAIL:
        admin_user = get_user_by_email(ADMIN_EMAIL)
        if admin_user is not None and admin_user["email_verified"]:
            set_admin(admin_user["id"], True)
            logger.info("Admin rights ensured for %s", ADMIN_EMAIL)
        else:
            logger.warning(
                "WYB_ADMIN_EMAIL is set, but there is no verified user with that e-mail"
            )
    if SMTP_HOST:
        logger.info("SMTP configured: %s:%s", SMTP_HOST, SMTP_PORT)
    else:
        logger.warning(
            "SMTP_HOST is empty: registration e-mails will not be sent "
            "(set SMTP_* in .env or WYB_DEV_MODE=true)"
        )
    if not DEV_MODE and not PUBLIC_URL:
        logger.warning(
            "WYB_PUBLIC_URL is empty: verification links will use the request Host "
            "header. Set it in production."
        )
    if DEV_MODE:
        logger.warning(
            "WYB_DEV_MODE is enabled: e-mails are disabled and registration "
            "signs in automatically. Do not use this in production."
        )
    if not DEV_MODE and not INVITE_CODE:
        logger.warning(
            "WYB_INVITE_CODE is empty: anyone who can reach the site may register."
        )
    start_realtime()
    start_reminders()
    yield
    await stop_reminders()
    await stop_realtime()


docs_enabled = DEV_MODE or ENABLE_DOCS
app = FastAPI(
    title="WatchYourBody",
    description="Трекер состава тела по отчётам InBody",
    version="2.1.0",
    lifespan=lifespan,
    docs_url="/docs" if docs_enabled else None,
    redoc_url=None,
    openapi_url="/openapi.json" if docs_enabled else None,
)

app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(OriginGuardMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts())

app.include_router(router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(friends_router, prefix="/api")
app.include_router(profile_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(ai_router, prefix="/api")

# Alias for uptime monitors and load balancers that probe the conventional
# root-level /health path. Same check as /api/health.
app.add_api_route("/health", health, methods=["GET"], include_in_schema=False)

if FRONTEND_DIR.is_dir() and (FRONTEND_DIR / "index.html").is_file():
    for subdirectory in ("dist", "assets"):
        path = FRONTEND_DIR / subdirectory
        if path.is_dir():
            app.mount(
                f"/{subdirectory}",
                StaticFiles(directory=path),
                name=subdirectory,
            )

    def _frontend_file(name: str) -> FileResponse:
        path = FRONTEND_DIR / name
        if not path.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(path)

    @app.get("/", include_in_schema=False)
    def frontend_index() -> FileResponse:
        return _frontend_file("index.html")

    @app.get("/index.html", include_in_schema=False)
    def frontend_index_html() -> FileResponse:
        return _frontend_file("index.html")

    @app.get("/styles.css", include_in_schema=False)
    def frontend_styles() -> FileResponse:
        return _frontend_file("styles.css")

    @app.get("/theme-init.js", include_in_schema=False)
    def frontend_theme() -> FileResponse:
        return _frontend_file("theme-init.js")

    @app.get("/sw.js", include_in_schema=False)
    def frontend_service_worker() -> FileResponse:
        return _frontend_file("sw.js")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def frontend_manifest() -> FileResponse:
        return _frontend_file("manifest.webmanifest")

    @app.get("/favicon.svg", include_in_schema=False)
    def frontend_favicon() -> FileResponse:
        return _frontend_file("favicon.svg")

else:  # pragma: no cover - development fallback
    @app.get("/")
    def frontend_missing() -> dict[str, str]:
        return {
            "detail": (
                "Фронтенд не собран. Выполните `npm install && npm run build` "
                "в папке frontend."
            )
        }
