"""Authentication endpoints: registration, login and e-mail verification."""

from __future__ import annotations

import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import db
from ..core.auth import (
    clear_session_cookie,
    create_session,
    get_current_user,
    hash_password,
    hash_token,
    new_password_reset_token,
    new_verification_token,
    normalize_email,
    public_base_url,
    public_user,
    session_token,
    set_session_cookie,
    valid_email,
    verify_password,
    verify_password_or_dummy,
)
from ..core.config import DEV_MODE, INVITE_CODE, SMTP_HOST
from ..core.rate_limit import check as check_rate_limit
from ..core.rate_limit import client_ip
from ..services.mailer import send_password_reset_email, send_verification_email
from .schemas import (
    AuthProvidersOut,
    LoginIn,
    RegisterIn,
    RegisterResult,
    ResendVerificationIn,
    ResetPasswordIn,
    UserOut,
    VerifyEmailIn,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _verification_url(request: Request, token: str) -> str:
    # The token lives in the URL fragment: browsers do not send it to the
    # server, so it does not leak into access logs or Referer headers.
    return f"{public_base_url(request)}/#verify={token}"


@router.get("/providers", response_model=AuthProvidersOut)
def providers() -> dict:
    return {"email": True, "invite_required": bool(INVITE_CODE)}


@router.get("/session")
def session(request: Request) -> dict:
    """Public endpoint: returns the signed-in user or null without a 401."""
    token = session_token(request)
    user = db.get_user_by_session(hash_token(token)) if token else None
    return {"user": public_user(user) if user else None}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)) -> dict:
    return public_user(user)


@router.post("/register", response_model=RegisterResult, status_code=201)
def register(payload: RegisterIn, request: Request, response: Response) -> dict:
    check_rate_limit(f"register:{client_ip(request)}", 5, 600)
    if not SMTP_HOST and not DEV_MODE:
        raise HTTPException(
            status_code=503,
            detail=(
                "Отправка писем не настроена. Создайте .env в корне проекта, "
                "заполните SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD и SMTP_FROM "
                "(или включите WYB_DEV_MODE для локального запуска) и перезапустите сервер."
            ),
        )
    email = normalize_email(payload.email)
    if not valid_email(email):
        raise HTTPException(status_code=400, detail="Введите корректный адрес почты")
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Пароль должен быть не короче 8 символов")
    if INVITE_CODE and not hmac.compare_digest(payload.invite_code or "", INVITE_CODE):
        raise HTTPException(status_code=403, detail="Неверный код приглашения")

    display_name = (payload.display_name or email.split("@")[0]).strip()[:80]
    if not display_name:
        display_name = email.split("@")[0]

    try:
        user = db.create_user(
            email=email,
            password_hash=hash_password(payload.password),
            display_name=display_name,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=409, detail="Эта почта уже зарегистрирована"
        ) from exc

    if DEV_MODE:
        # Local development: no e-mail round-trip. Treat the address as
        # verified and sign the user in right away.
        db.mark_email_verified(user["id"])
        db.claim_orphan_measurements(user["id"])
        ip = client_ip(request)
        user_agent = request.headers.get("user-agent")
        session = create_session(user["id"], ip=ip, user_agent=user_agent)
        db.record_login_event(
            user_id=user["id"],
            email=user["email"],
            ip=ip,
            user_agent=user_agent,
            success=True,
            method="register",
            reason="auto_login",
        )
        set_session_cookie(response, session, request)
        return {
            "detail": "Аккаунт создан. Вы вошли в аккаунт.",
            "email_sent": False,
            "verification_url": None,
            "auto_login": True,
        }

    token, token_hash, expires_at = new_verification_token()
    db.save_verification_token(user["id"], token_hash, expires_at)
    url = _verification_url(request, token)
    sent = send_verification_email(user["email"], user["display_name"], url)
    if not sent and not DEV_MODE:
        db.delete_user(user["id"])
        raise HTTPException(
            status_code=503,
            detail=(
                "Не удалось отправить письмо подтверждения. "
                "Проверьте SMTP-настройки и попробуйте снова."
            ),
        )

    return {
        "detail": "Аккаунт создан. Подтвердите почту, чтобы войти.",
        "email_sent": sent,
        "verification_url": url if DEV_MODE else None,
    }


@router.post("/resend-verification", response_model=RegisterResult)
def resend_verification(payload: ResendVerificationIn, request: Request) -> dict:
    check_rate_limit(f"resend:{client_ip(request)}", 5, 600)
    if not SMTP_HOST and not DEV_MODE:
        raise HTTPException(
            status_code=503,
            detail=(
                "Отправка писем не настроена на сервере. "
                "Проверьте SMTP_* в .env и перезапустите приложение."
            ),
        )
    email = normalize_email(payload.email)
    user = db.get_user_by_email(email)
    result = {
        "detail": "Если почта зарегистрирована и не подтверждена, письмо отправлено.",
        "email_sent": False,
        "verification_url": None,
    }
    if user is None or user["email_verified"]:
        return result

    sent_at = user.get("verification_sent_at")
    if sent_at and time.time() - int(sent_at) < 60:
        raise HTTPException(
            status_code=429, detail="Письмо уже отправлено. Подождите минуту."
        )

    token, token_hash, expires_at = new_verification_token()
    db.save_verification_token(user["id"], token_hash, expires_at)
    url = _verification_url(request, token)
    result["email_sent"] = send_verification_email(
        user["email"], user["display_name"], url
    )
    if DEV_MODE:
        result["verification_url"] = url
    return result


@router.post("/verify-email")
def verify_email(payload: VerifyEmailIn, request: Request) -> dict:
    check_rate_limit(f"verify:{client_ip(request)}", 30, 600)
    user = db.find_user_by_verification(hash_token(payload.token))
    if user is None:
        raise HTTPException(
            status_code=400,
            detail="Ссылка подтверждения недействительна или истекла",
        )
    db.mark_email_verified(user["id"])
    db.claim_orphan_measurements(user["id"])
    return {"detail": "Почта подтверждена. Теперь можно войти."}


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, request: Request, response: Response) -> dict:
    email = normalize_email(payload.email)
    ip = client_ip(request)
    user_agent = request.headers.get("user-agent")
    check_rate_limit(f"login-ip:{ip}", 20, 300)
    check_rate_limit(f"login:{email}", 5, 300)
    user = db.get_user_by_email(email)
    if user is None:
        verify_password_or_dummy(payload.password, None)
        db.record_login_event(
            user_id=None,
            email=email,
            ip=ip,
            user_agent=user_agent,
            success=False,
            reason="bad_password",
        )
        raise HTTPException(status_code=401, detail="Неверная почта или пароль")
    if not verify_password(payload.password, user["password_hash"]):
        db.record_login_event(
            user_id=user["id"],
            email=email,
            ip=ip,
            user_agent=user_agent,
            success=False,
            reason="bad_password",
        )
        raise HTTPException(status_code=401, detail="Неверная почта или пароль")
    if not user["email_verified"]:
        db.record_login_event(
            user_id=user["id"],
            email=email,
            ip=ip,
            user_agent=user_agent,
            success=False,
            reason="unverified",
        )
        raise HTTPException(
            status_code=403,
            detail="Сначала подтвердите почту. Проверьте письмо или запросите его повторно.",
        )
    token = create_session(user["id"], ip=ip, user_agent=user_agent)
    db.record_login_event(
        user_id=user["id"],
        email=email,
        ip=ip,
        user_agent=user_agent,
        success=True,
        reason="ok",
    )
    set_session_cookie(response, token, request)
    return public_user(user)


@router.post("/forgot-password", response_model=RegisterResult)
def forgot_password(payload: ResendVerificationIn, request: Request) -> dict:
    check_rate_limit(f"forgot:{client_ip(request)}", 5, 600)
    email = normalize_email(payload.email)
    user = db.get_user_by_email(email)
    result = {
        "detail": "Если почта зарегистрирована, письмо со ссылкой отправлено.",
        "email_sent": False,
        "verification_url": None,
    }
    if user is None:
        return result

    sent_at = user.get("password_reset_sent_at")
    if sent_at and time.time() - int(sent_at) < 60:
        raise HTTPException(
            status_code=429, detail="Письмо уже отправлено. Подождите минуту."
        )

    token, token_hash, expires_at = new_password_reset_token()
    db.save_password_reset_token(user["id"], token_hash, expires_at)
    url = f"{public_base_url(request)}/#reset={token}"
    result["email_sent"] = send_password_reset_email(
        user["email"], user["display_name"], url
    )
    if DEV_MODE:
        result["verification_url"] = url
    return result


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, request: Request) -> dict:
    check_rate_limit(f"reset:{client_ip(request)}", 10, 600)
    if len(payload.new_password) < 8:
        raise HTTPException(
            status_code=400, detail="Пароль должен быть не короче 8 символов"
        )
    user = db.find_user_by_password_reset(hash_token(payload.token))
    if user is None:
        raise HTTPException(
            status_code=400, detail="Ссылка сброса недействительна или истекла"
        )
    db.set_password(user["id"], hash_password(payload.new_password))
    db.delete_sessions_for_user(user["id"])
    db.record_login_event(
        user_id=user["id"],
        email=user["email"],
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
        success=True,
        method="password_reset",
        reason="completed",
    )
    return {"detail": "Пароль изменён. Войдите с новым паролем."}


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    token = session_token(request)
    if token:
        db.delete_session(hash_token(token))
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response
