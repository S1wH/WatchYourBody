"""Admin panel API: users, sessions, password resets and the login journal."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from .. import db
from ..core.auth import (
    get_admin_user,
    new_password_reset_token,
    public_base_url,
    public_user,
)
from ..core.config import DEV_MODE
from ..core.rate_limit import check as check_rate_limit
from ..services.mailer import send_password_reset_email
from .schemas import (
    AdminAccessIn,
    AdminSessionsResult,
    AdminUserDetails,
    AdminUserOut,
    LoginEventOut,
    RegisterResult,
    UserOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def _limit(admin: dict) -> None:
    check_rate_limit(f"admin:{admin['id']}", 60, 60)


def _target(user_id: int) -> dict:
    target = db.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    return target


@router.get("/users", response_model=list[AdminUserOut])
def search_users(
    query: str = "",
    limit: int = 50,
    admin: dict = Depends(get_admin_user),
) -> list[dict]:
    _limit(admin)
    return db.search_users(query, limit=min(max(limit, 1), 200))


@router.get("/users/{user_id}", response_model=AdminUserDetails)
def user_details(
    user_id: int,
    admin: dict = Depends(get_admin_user),
) -> dict:
    _limit(admin)
    target = _target(user_id)
    return {
        "user": public_user(target),
        "sessions": db.list_sessions(user_id),
        "measurements_count": db.count_measurements(user_id),
        "recent_logins": db.list_login_events(user_id, limit=20),
    }


@router.post("/users/{user_id}/reset-password", response_model=RegisterResult)
def reset_user_password(
    user_id: int,
    request: Request,
    admin: dict = Depends(get_admin_user),
) -> dict:
    _limit(admin)
    target = _target(user_id)
    token, token_hash, expires_at = new_password_reset_token()
    db.save_password_reset_token(user_id, token_hash, expires_at)
    url = f"{public_base_url(request)}/#reset={token}"
    sent = send_password_reset_email(target["email"], target["display_name"], url)
    if not sent and not DEV_MODE:
        raise HTTPException(
            status_code=503,
            detail="Не удалось отправить письмо сброса. Проверьте SMTP-настройки.",
        )
    return {
        "detail": "Ссылка сброса отправлена на почту пользователя."
        if sent
        else "Письмо не отправлено, но ссылка доступна в dev-режиме.",
        "email_sent": sent,
        "verification_url": url if DEV_MODE else None,
    }


@router.post("/users/{user_id}/logout-all", response_model=AdminSessionsResult)
def logout_all_sessions(
    user_id: int,
    admin: dict = Depends(get_admin_user),
) -> dict:
    _limit(admin)
    _target(user_id)
    return {"sessions_terminated": db.delete_sessions_for_user(user_id)}


@router.patch("/users/{user_id}/admin", response_model=UserOut)
def change_admin_rights(
    user_id: int,
    payload: AdminAccessIn,
    admin: dict = Depends(get_admin_user),
) -> dict:
    _limit(admin)
    if user_id == admin["id"]:
        raise HTTPException(
            status_code=400,
            detail="Нельзя менять собственные права администратора",
        )
    _target(user_id)
    updated = db.set_admin(user_id, payload.is_admin)
    assert updated is not None
    return public_user(updated)


@router.get("/logins", response_model=list[LoginEventOut])
def login_journal(
    user_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
    admin: dict = Depends(get_admin_user),
) -> list[dict]:
    _limit(admin)
    return db.list_login_events(
        user_id=user_id,
        limit=min(max(limit, 1), 500),
        offset=max(offset, 0),
    )
