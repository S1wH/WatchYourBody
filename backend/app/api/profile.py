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
from ..core.config import DEV_MODE
from ..core.rate_limit import check as check_rate_limit
from ..services.mailer import send_verification_email
from .schemas import GoalsIn, ProfileUpdateIn, ProfileUpdateResult, UserOut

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
