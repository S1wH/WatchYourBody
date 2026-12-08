"""FastAPI entry point: API + static frontend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import router
from .auth_api import router as auth_router
from .config import FRONTEND_DIR
from .db import init_db
from .friends_api import router as friends_router

logging.getLogger("pdfminer").setLevel(logging.ERROR)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="WatchYourBody",
    description="Трекер состава тела по отчётам InBody",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(friends_router, prefix="/api")

if FRONTEND_DIR.is_dir() and (FRONTEND_DIR / "index.html").is_file():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
else:  # pragma: no cover - development fallback
    @app.get("/")
    def frontend_missing() -> dict[str, str]:
        return {
            "detail": (
                "Фронтенд не собран. Выполните `npm install && npm run build` "
                "в папке frontend."
            )
        }
