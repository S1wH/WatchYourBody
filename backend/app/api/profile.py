"""Profile: avatar, e-mail and sex."""

from __future__ import annotations

import base64
import io
from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from .. import db
from ..core.auth import (
    get_current_user,
    new_verification_token,
    normalize_email,
    public_base_url,
    public_user,
    valid_email,
    verify_password,
)
from ..core.config import DEV_MODE, VAPID_PUBLIC_KEY
from ..core.rate_limit import check as check_rate_limit
from ..services.mailer import send_verification_email
from ..services.notifications import send_test_notification
from ..services.web_push import (
    PushEndpointError,
    push_available,
    validate_endpoint,
)
from .schemas import (
    GoalsIn,
    NotificationSettingsIn,
    NotificationSettingsOut,
    ProfileUpdateIn,
    ProfileUpdateResult,
    PushEndpointIn,
    PushSubscriptionIn,
    UserOut,
)

router = APIRouter(prefix="/profile", tags=["profile"])

MAX_AVATAR_BYTES = 15 * 1024 * 1024
MAX_AVATAR_PIXELS = 40_000_000
AVATAR_SIZE = 256


@router.patch("", response_model=ProfileUpdateResult)
def update_profile(
    payload: ProfileUpdateIn,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"profile:{user['id']}", 20, 300)
    updated = user

    if payload.sex is not None:
        if payload.sex not in {"male", "female"}:
            raise HTTPException(status_code=400, detail="Пол: male или female")
        updated = db.set_user_sex(user["id"], payload.sex)

    if payload.birth_date is not None:
        raw = payload.birth_date.strip()
        if raw:
            try:
                born = date.fromisoformat(raw)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400, detail="Дата рождения в формате ГГГГ-ММ-ДД"
                ) from exc
            if born > date.today() or born.year < 1900:
                raise HTTPException(status_code=400, detail="Проверьте дату рождения")
            value = born.isoformat()
        else:
            value = None
        updated = db.set_user_birth_date(user["id"], value)

    email_changed = False
    verification_sent = False
    verification_url = None

    if payload.email is not None:
        email = normalize_email(payload.email)
        if not valid_email(email):
            raise HTTPException(status_code=400, detail="Введите корректный адрес почты")
        if email != (user["email"] or "").lower():
            if user["password_hash"] and not verify_password(
                payload.current_password or "", user["password_hash"]
            ):
                raise HTTPException(
                    status_code=403,
                    detail="Для смены почты введите текущий пароль",
                )
            try:
                updated = db.set_user_email(user["id"], email)
            except ValueError as exc:
                raise HTTPException(
                    status_code=409, detail="Эта почта уже используется"
                ) from exc

            email_changed = True
            token, token_hash, expires_at = new_verification_token()
            db.save_verification_token(user["id"], token_hash, expires_at)
            url = f"{public_base_url(request)}/#verify={token}"
            verification_sent = send_verification_email(
                email, updated["display_name"], url
            )
            if DEV_MODE:
                verification_url = url

    return {
        "user": public_user(updated),
        "email_changed": email_changed,
        "verification_sent": verification_sent,
        "verification_url": verification_url,
    }


@router.put("/goals", response_model=UserOut)
def update_goals(
    payload: GoalsIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"goals:{user['id']}", 30, 300)
    updated = db.set_user_goals(
        user["id"],
        payload.weight_kg,
        payload.body_fat_pct,
        payload.muscle_mass_kg,
    )
    return public_user(updated)


def _notification_settings(user: dict) -> dict:
    weekdays = db.training_days(user["id"])
    times = db.training_schedule(user["id"]) or {
        day: user.get("training_time") or "09:00" for day in weekdays
    }
    return {
        "new_report": bool(user.get("notify_new_report", 1)),
        "inactivity": bool(user.get("notify_inactivity", 1)),
        "goals": bool(user.get("notify_goals", 1)),
        "training": bool(user.get("notify_training", 1)),
        "messages": bool(user.get("notify_messages", 1)),
        "training_time": user.get("training_time") or "09:00",
        "training_days": weekdays,
        "training_times": times,
        "push_available": push_available(),
        "push_subscriptions": db.count_push_subscriptions(user["id"]),
        "vapid_public_key": VAPID_PUBLIC_KEY or None,
    }


@router.get("/notifications", response_model=NotificationSettingsOut)
def notifications(user: dict = Depends(get_current_user)) -> dict:
    return _notification_settings(user)


@router.put("/notifications", response_model=NotificationSettingsOut)
def update_notifications(
    payload: NotificationSettingsIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"notifications:{user['id']}", 30, 300)
    try:
        hours, minutes = (int(part) for part in payload.training_time.split(":"))
        if not (0 <= hours < 24 and 0 <= minutes < 60):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Время в формате ЧЧ:ММ") from exc
    if any(day < 0 or day > 6 for day in payload.training_days):
        raise HTTPException(status_code=400, detail="День недели: 0–6")
    if payload.training_schedule is not None:
        for day, value in payload.training_schedule.items():
            if not (0 <= int(day) <= 6):
                raise HTTPException(status_code=400, detail="День недели: 0–6")
            try:
                hours_part, minutes_part = (int(part) for part in value.split(":"))
                if not (0 <= hours_part < 24 and 0 <= minutes_part < 60):
                    raise ValueError
            except (ValueError, AttributeError) as exc:
                raise HTTPException(
                    status_code=400, detail="Время тренировки в формате ЧЧ:ММ"
                ) from exc

    updated = db.set_notification_settings(
        user["id"],
        new_report=payload.new_report,
        inactivity=payload.inactivity,
        goals=payload.goals,
        training=payload.training,
        messages=payload.messages,
        training_time=f"{hours:02d}:{minutes:02d}",
    )
    if payload.training_schedule is not None:
        db.set_training_schedule(
            user["id"],
            [(int(day), value) for day, value in payload.training_schedule.items()],
        )
    else:
        db.set_training_days(user["id"], payload.training_days)
    return _notification_settings(updated)


@router.post("/notifications/subscribe", response_model=NotificationSettingsOut)
def subscribe_push(
    payload: PushSubscriptionIn,
    request: Request,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"push-subscribe:{user['id']}", 20, 300)
    endpoint = payload.endpoint.strip()
    try:
        validate_endpoint(endpoint)
    except PushEndpointError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    p256dh = (payload.keys.get("p256dh") or "").strip()
    auth_key = (payload.keys.get("auth") or "").strip()
    if not p256dh or not auth_key:
        raise HTTPException(status_code=400, detail="Некорректная push-подписка")
    db.upsert_push_subscription(
        user["id"],
        endpoint,
        p256dh,
        auth_key,
        request.headers.get("user-agent"),
    )
    return _notification_settings(db.get_user_by_id(user["id"]))


@router.delete("/notifications/subscribe", response_model=NotificationSettingsOut)
def unsubscribe_push(
    payload: PushEndpointIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"push-unsubscribe:{user['id']}", 20, 300)
    db.delete_push_subscription(user["id"], payload.endpoint.strip())
    return _notification_settings(db.get_user_by_id(user["id"]))


@router.post("/notifications/test")
def test_notifications(user: dict = Depends(get_current_user)) -> dict:
    check_rate_limit(f"notify-test:{user['id']}", 5, 300)
    if not send_test_notification(user["id"]):
        raise HTTPException(
            status_code=400,
            detail="Не удалось отправить. Включите push-уведомления в браузере.",
        )
    return {"detail": "Тестовое уведомление отправлено"}


@router.post("/avatar", response_model=UserOut)
async def upload_avatar(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"avatar:{user['id']}", 20, 300)
    payload = await file.read(MAX_AVATAR_BYTES + 1)
    if len(payload) > MAX_AVATAR_BYTES:
        raise HTTPException(status_code=413, detail="Аватар должен быть не больше 15 МБ")
    if not payload:
        raise HTTPException(status_code=400, detail="Файл пустой")

    try:
        with Image.open(io.BytesIO(payload)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(payload)) as source:
            if source.width * source.height > MAX_AVATAR_PIXELS:
                raise HTTPException(
                    status_code=400,
                    detail="Разрешение изображения слишком большое. Используйте фото до 40 Мп.",
                )
            image = ImageOps.exif_transpose(source).convert("RGB")
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Не удалось прочитать изображение. Загрузите JPG, PNG или WebP.",
        ) from exc

    image = ImageOps.fit(
        image,
        (AVATAR_SIZE, AVATAR_SIZE),
        method=Image.Resampling.LANCZOS,
    )
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85, optimize=True)
    data_url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode(
        "ascii"
    )

    updated = db.set_user_avatar(user["id"], data_url)
    return public_user(updated)
