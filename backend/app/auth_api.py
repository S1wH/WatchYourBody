"""Authentication endpoints: email/password and OAuth (Google, VK ID)."""

from __future__ import annotations

import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from . import db
from .config import INVITE_CODE
from .auth import (
    OAUTH_STATE_COOKIE,
    OAUTH_VERIFIER_COOKIE,
    OAuthError,
    available_providers,
    build_authorize_url,
    clear_oauth_cookies,
    clear_session_cookie,
    code_challenge,
    create_session,
    fetch_oauth_profile,
    get_current_user,
    hash_password,
    hash_token,
    make_verifier,
    normalize_email,
    oauth_error_redirect,
    oauth_redirect_uri,
    provider_configured,
    public_user,
    session_token,
    set_oauth_cookies,
    set_session_cookie,
    valid_email,
    verify_password,
)
from .schemas import AuthProvidersOut, LoginIn, RegisterIn, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/providers", response_model=AuthProvidersOut)
def providers() -> dict[str, bool]:
    return available_providers()


@router.get("/session")
def session(request: Request) -> dict:
    """Public endpoint: returns the signed-in user or null without a 401."""
    token = session_token(request)
    user = db.get_user_by_session(hash_token(token)) if token else None
    return {"user": public_user(user) if user else None}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)) -> dict:
    return public_user(user)


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterIn, request: Request, response: Response) -> dict:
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

    db.claim_orphan_measurements(user["id"])
    token = create_session(user["id"])
    set_session_cookie(response, token, request)
    return public_user(user)


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, request: Request, response: Response) -> dict:
    email = normalize_email(payload.email)
    user = db.get_user_by_email(email)
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Неверная почта или пароль")
    token = create_session(user["id"])
    set_session_cookie(response, token, request)
    return public_user(user)


@router.post("/logout", status_code=204)
def logout(request: Request) -> Response:
    token = session_token(request)
    if token:
        db.delete_session(hash_token(token))
    response = Response(status_code=204)
    clear_session_cookie(response)
    return response


@router.get("/oauth/{provider}/start")
def oauth_start(provider: str, request: Request) -> RedirectResponse:
    if provider not in {"google", "vk"}:
        raise HTTPException(status_code=404, detail="Неизвестный провайдер")
    if not provider_configured(provider):
        raise HTTPException(
            status_code=503,
            detail=f"Вход через {provider} не настроен на сервере",
        )

    state = secrets.token_urlsafe(32)
    verifier = make_verifier() if provider == "vk" else None
    challenge = code_challenge(verifier) if verifier else None
    url = build_authorize_url(
        provider,
        oauth_redirect_uri(provider, request),
        state,
        challenge,
    )
    response = RedirectResponse(url=url, status_code=302)
    set_oauth_cookies(response, request, state, verifier)
    return response


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    request: Request,
    code: str | None = None,
    state: str | None = None,
    device_id: str | None = None,
    error: str | None = None,
) -> Response:
    if provider not in {"google", "vk"}:
        raise HTTPException(status_code=404, detail="Неизвестный провайдер")

    def fail(reason: str) -> Response:
        response = oauth_error_redirect(reason)
        clear_oauth_cookies(response)
        return response

    if error:
        return fail("access_denied")

    state_cookie = request.cookies.get(OAUTH_STATE_COOKIE)
    if not state or not state_cookie or not hmac.compare_digest(state, state_cookie):
        return fail("state_mismatch")
    if not code:
        return fail("provider_error")

    verifier = request.cookies.get(OAUTH_VERIFIER_COOKIE)
    try:
        profile = fetch_oauth_profile(
            provider,
            code=code,
            redirect_uri=oauth_redirect_uri(provider, request),
            verifier=verifier,
            device_id=device_id,
            state=state,
        )
        user, created = db.upsert_oauth_user(
            provider=profile["provider"],
            subject=profile["subject"],
            email=profile["email"],
            display_name=profile["display_name"],
            avatar_url=profile["avatar_url"],
        )
    except OAuthError as exc:
        return fail(exc.code)
    except ValueError as exc:
        return fail("account_conflict" if str(exc) == "account_conflict" else "provider_error")

    if created:
        db.claim_orphan_measurements(user["id"])

    token = create_session(user["id"])
    response = RedirectResponse(url="/", status_code=303)
    set_session_cookie(response, token, request)
    clear_oauth_cookies(response)
    return response
