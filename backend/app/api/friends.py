"""Friends: requests, accepted list and read-only progress of main metrics."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response

from .. import db
from ..core.auth import get_current_user, public_user
from ..core.rate_limit import check as check_rate_limit
from .schemas import (
    FriendOut,
    FriendProgressOut,
    FriendRequestIn,
    FriendRequestResult,
    FriendRequestsOut,
    PartnerIn,
    UserOut,
)

router = APIRouter(prefix="/friends", tags=["friends"])


def _delta(latest: dict[str, Any] | None, previous: dict[str, Any] | None, key: str) -> float | None:
    if not latest or not previous:
        return None
    a, b = latest.get(key), previous.get(key)
    if a is None or b is None:
        return None
    return round(float(a) - float(b), 1)


def _friend_payload(friend: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    latest = rows[0] if rows else None
    previous = rows[1] if len(rows) > 1 else None
    return {
        "id": friend["id"],
        "display_name": friend["display_name"],
        "avatar_url": friend["avatar_url"],
        "sex": friend.get("sex"),
        "latest": latest,
        "weight_delta": _delta(latest, previous, "weight_kg"),
        "muscle_delta": _delta(latest, previous, "muscle_mass_kg"),
        "fat_delta": _delta(latest, previous, "body_fat_pct"),
    }


@router.get("", response_model=list[FriendOut])
def friends(user: dict = Depends(get_current_user)) -> list[dict[str, Any]]:
    return [
        _friend_payload(friend, db.main_measurements(friend["id"], limit=2))
        for friend in db.list_friends(user["id"])
    ]


@router.get("/requests", response_model=FriendRequestsOut)
def requests(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    return db.list_friend_requests(user["id"])


@router.post("/requests", response_model=FriendRequestResult, status_code=201)
def send_request(
    payload: FriendRequestIn,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    check_rate_limit(f"friend-request:{user['id']}", 20, 600)
    try:
        result = db.send_friend_request(user["id"], payload.query)
    except LookupError as exc:
        raise HTTPException(
            status_code=404, detail="Пользователь с такой почтой или кодом не найден"
        ) from exc
    except ValueError as exc:
        mapping = {
            "self_request": "Нельзя добавить в друзья самого себя",
            "already_friends": "Вы уже друзья",
            "already_sent": "Заявка уже отправлена",
        }
        raise HTTPException(
            status_code=409, detail=mapping.get(str(exc), "Не удалось отправить заявку")
        ) from exc

    target = result["user"]
    return {
        "status": result["status"],
        "friendship_id": result["friendship_id"],
        "user": {
            "id": target["id"],
            "display_name": target["display_name"],
            "avatar_url": target["avatar_url"],
        },
    }


@router.put("/partner", response_model=UserOut)
def set_partner(
    payload: PartnerIn,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    if payload.friend_id is not None:
        if not db.are_friends(user["id"], payload.friend_id):
            raise HTTPException(
                status_code=403, detail="Парой можно выбрать только друга"
            )
        if db.get_user_by_id(payload.friend_id) is None:
            raise HTTPException(status_code=404, detail="Пользователь не найден")
    updated = db.set_user_partner(user["id"], payload.friend_id)
    return public_user(updated)


@router.post("/requests/{request_id}/accept", status_code=204)
def accept_request(request_id: int, user: dict = Depends(get_current_user)) -> Response:
    if not db.accept_friend_request(request_id, user["id"]):
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    return Response(status_code=204)


@router.post("/requests/{request_id}/decline", status_code=204)
def decline_request(request_id: int, user: dict = Depends(get_current_user)) -> Response:
    if not db.decline_friend_request(request_id, user["id"]):
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    return Response(status_code=204)


@router.delete("/{friend_id}", status_code=204)
def remove_friend(friend_id: int, user: dict = Depends(get_current_user)) -> Response:
    if not db.remove_friend(user["id"], friend_id):
        raise HTTPException(status_code=404, detail="Друг не найден")
    return Response(status_code=204)


@router.get("/{friend_id}/progress", response_model=FriendProgressOut)
def friend_progress(
    friend_id: int,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    if not db.are_friends(user["id"], friend_id):
        raise HTTPException(status_code=403, detail="Прогресс доступен только друзьям")
    friend = db.get_user_by_id(friend_id)
    if friend is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    rows = db.main_measurements(friend_id, limit=100)
    return {
        "friend": {
            "id": friend["id"],
            "display_name": friend["display_name"],
            "avatar_url": friend["avatar_url"],
            "sex": friend.get("sex"),
        },
        "latest": rows[0] if rows else None,
        "series": list(reversed(rows)),
    }
