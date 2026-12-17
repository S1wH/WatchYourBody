"""AI progress insights."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from .. import db
from ..core.auth import get_current_user
from ..core.rate_limit import check as check_rate_limit
from ..services.ai_insights import generate_progress_insight

router = APIRouter(prefix="/ai", tags=["ai"])


def _insight(user: dict, force: bool) -> dict:
    check_rate_limit(f"ai-insight:{user['id']}", 10, 300)
    rows = db.list_measurements(user["id"], limit=12)
    return generate_progress_insight(user, rows, force=force)


@router.get("/progress-insight")
def progress_insight(user: dict = Depends(get_current_user)) -> dict:
    return _insight(user, False)


@router.post("/progress-insight/refresh")
def refresh_progress_insight(user: dict = Depends(get_current_user)) -> dict:
    return _insight(user, True)
