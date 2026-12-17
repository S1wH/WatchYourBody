"""1:1 chats between friends: conversations, text and media messages."""

from __future__ import annotations

import logging

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse

from .. import db
from ..core.auth import SESSION_COOKIE, get_current_user, hash_token
from ..core.config import CHAT_MEDIA_MAX_BYTES, PUBLIC_URL
from ..core.rate_limit import check as check_rate_limit
from ..services import chat_media
from ..services.chat_realtime import manager, publish_chat_event
from ..services.notifications import notify_user
from .schemas import (
    ChatAttachmentOut,
    ChatConversationOut,
    ChatMessageIn,
    ChatMessageOut,
    ChatMessagePage,
    CreateConversationIn,
)

router = APIRouter(prefix="/chats", tags=["chats"])
logger = logging.getLogger(__name__)


def _conversation_or_404(conversation_id: int, user_id: int) -> dict:
    conversation = db.conversation_for_user(conversation_id, user_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Чат не найден")
    return conversation


def _peer_id(conversation: dict, user_id: int) -> int:
    if conversation["user_low"] == user_id:
        return conversation["user_high"]
    return conversation["user_low"]


def _attachment(row: dict) -> ChatAttachmentOut | None:
    if not row.get("attachment_id"):
        return None
    return ChatAttachmentOut(
        id=row["attachment_id"],
        kind=row["attachment_kind"],
        mime=row["attachment_mime"],
        width=row.get("attachment_width"),
        height=row.get("attachment_height"),
        size_bytes=row.get("attachment_size") or 0,
        url=f"/api/chats/media/{row['attachment_id']}",
        view_once=bool(row.get("attachment_view_once")),
        duration_ms=row.get("attachment_duration_ms"),
    )


def _message(row: dict, user_id: int) -> ChatMessageOut:
    return ChatMessageOut(
        id=row["id"],
        conversation_id=row["conversation_id"],
        sender_id=row["sender_id"],
        sender_name=row["sender_name"],
        text=row["text"],
        attachment=_attachment(row),
        edited_at=row.get("edited_at"),
        created_at=row["created_at"],
        mine=row["sender_id"] == user_id,
    )


async def _publish_message(
    message: ChatMessageOut, conversation: dict, sender_id: int
) -> None:
    payload = message.model_dump()
    payload.pop("mine", None)
    await publish_chat_event(
        [sender_id, _peer_id(conversation, sender_id)],
        {
            "type": "message",
            "conversation_id": conversation["id"],
            "message": payload,
        },
    )


def _notify_peer(
    conversation: dict,
    sender: dict,
    text: str | None,
    kind: str | None = None,
) -> None:
    peer_id = _peer_id(conversation, sender["id"])
    preview = (text or "").strip()[:120]
    if not preview:
        preview = {
            "image": "Фото",
            "video": "Видео",
            "audio": "Голосовое",
            "video_note": "Кружок",
        }.get(kind or "", "Новое сообщение")
    try:
        notify_user(peer_id, "messages", f"{sender['display_name']}: {preview}")
    except Exception:  # noqa: BLE001 - notifications must not break sending
        logger.exception("Chat notification failed")


def _preview(row: dict | None) -> str | None:
    if row is None:
        return None
    text = (row.get("text") or "").strip()
    if text:
        return text[:80]
    kind = row.get("attachment_kind")
    if kind == "image":
        return "Одноразовое фото" if row.get("attachment_view_once") else "Фото"
    if kind == "video":
        return "Видео"
    if kind == "video_note":
        return "Кружок"
    if kind == "audio":
        return "Голосовое"
    return None


def _conversation_summary(conversation: dict, user_id: int) -> dict:
    peer = db.get_user_by_id(_peer_id(conversation, user_id))
    if peer is None:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    last = db.last_chat_message(conversation["id"], user_id)
    return {
        "id": conversation["id"],
        "peer": {
            "id": peer["id"],
            "display_name": peer["display_name"],
            "avatar_url": peer["avatar_url"],
        },
        "last_message": _preview(last),
        "last_message_at": last["created_at"] if last else None,
        "unread": db.unread_count(conversation["id"], user_id),
    }


@router.get("/conversations", response_model=list[ChatConversationOut])
def conversations(user: dict = Depends(get_current_user)) -> list[dict]:
    return [
        _conversation_summary(conversation, user["id"])
        for conversation in db.list_conversations_for_user(user["id"])
    ]


@router.post("/conversations", response_model=ChatConversationOut)
def create_conversation(
    payload: CreateConversationIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"chat-create:{user['id']}", 20, 60)
    if not db.are_friends(user["id"], payload.friend_id):
        raise HTTPException(
            status_code=403,
            detail="Начать чат можно только с другом",
        )
    conversation = db.get_or_create_conversation(user["id"], payload.friend_id)
    return _conversation_summary(conversation, user["id"])


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ChatMessagePage,
)
def messages(
    conversation_id: int,
    before_id: int | None = None,
    limit: int = 30,
    user: dict = Depends(get_current_user),
) -> dict:
    _conversation_or_404(conversation_id, user["id"])
    rows, has_more = db.list_chat_messages(
        conversation_id,
        user["id"],
        before_id=before_id,
        limit=min(max(limit, 1), 100),
    )
    if db.unread_count(conversation_id, user["id"]) > 0:
        db.mark_conversation_read(conversation_id, user["id"])
    return {
        "messages": [_message(row, user["id"]) for row in rows],
        "has_more": has_more,
    }


@router.patch("/messages/{message_id}", response_model=ChatMessageOut)
async def edit_message(
    message_id: int,
    payload: ChatMessageIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"chat-edit:{user['id']}", 30, 60)
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Сообщение пустое")
    row = db.edit_chat_message(message_id, user["id"], text)
    if row is None:
        raise HTTPException(status_code=404, detail="Сообщение не найдено")
    message = _message(row, user["id"])
    conversation = db.get_conversation(row["conversation_id"])
    if conversation is not None:
        await publish_chat_event(
            [user["id"], _peer_id(conversation, user["id"])],
            {
                "type": "message_edited",
                "conversation_id": conversation["id"],
                "message_id": message_id,
            },
        )
    return message


@router.post("/conversations/{conversation_id}/read", status_code=204)
def mark_read(
    conversation_id: int,
    user: dict = Depends(get_current_user),
) -> Response:
    _conversation_or_404(conversation_id, user["id"])
    db.mark_conversation_read(conversation_id, user["id"])
    return Response(status_code=204)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ChatMessageOut,
    status_code=201,
)
async def send_message(
    conversation_id: int,
    payload: ChatMessageIn,
    user: dict = Depends(get_current_user),
) -> dict:
    check_rate_limit(f"chat-send:{user['id']}", 60, 60)
    conversation = _conversation_or_404(conversation_id, user["id"])
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Сообщение пустое")
    row = db.create_chat_message(conversation_id, user["id"], text)
    message = _message(row, user["id"])
    await _publish_message(message, conversation, user["id"])
    _notify_peer(conversation, user, text)
    return message


@router.post(
    "/conversations/{conversation_id}/media",
    response_model=ChatMessageOut,
    status_code=201,
)
async def send_media(
    conversation_id: int,
    file: UploadFile = File(...),
    text: str | None = Form(None),
    kind: str | None = Form(None),
    view_once: bool = Form(False),
    duration_ms: int | None = Form(None),
    user: dict = Depends(get_current_user),
) -> dict:
    if kind not in {None, "", "video_note"}:
        raise HTTPException(status_code=400, detail="Неизвестный тип вложения")
    if duration_ms is not None and (duration_ms < 0 or duration_ms > 24 * 3600 * 1000):
        raise HTTPException(status_code=400, detail="Некорректная длительность")
    mime = (file.content_type or "").split(";", 1)[0].strip().lower()
    if view_once and not mime.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Одноразово можно отправить только фото",
        )
    check_rate_limit(f"chat-media:{user['id']}", 12, 60)
    conversation = _conversation_or_404(conversation_id, user["id"])

    caption = (text or "").strip() or None
    if caption is not None and len(caption) > 4000:
        raise HTTPException(status_code=400, detail="Подпись слишком длинная")

    payload = await file.read(CHAT_MEDIA_MAX_BYTES + 1)
    if len(payload) > CHAT_MEDIA_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Файл больше {CHAT_MEDIA_MAX_BYTES // (1024 * 1024)} МБ",
        )

    saved: dict | None = None
    message: dict | None = None
    try:
        saved = chat_media.save_chat_media(
            payload,
            file.content_type or "application/octet-stream",
            file.filename,
            kind_hint=kind or None,
        )
        message = db.create_chat_message(conversation_id, user["id"], caption)
        db.add_chat_attachment(
            message_id=message["id"],
            uploader_id=user["id"],
            kind=saved["kind"],
            mime=saved["mime"],
            original_name=saved["original_name"],
            size_bytes=saved["size_bytes"],
            width=saved["width"],
            height=saved["height"],
            stored_name=saved["stored_name"],
            view_once=view_once,
            duration_ms=duration_ms,
        )
    except chat_media.MediaError as exc:
        if saved is not None:
            chat_media.delete_media(saved["stored_name"])
        if message is not None:
            db.delete_chat_message(message["id"])
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        if saved is not None:
            chat_media.delete_media(saved["stored_name"])
        if message is not None:
            db.delete_chat_message(message["id"])
        raise

    full = db.get_chat_message(message["id"])
    assert full is not None
    output = _message(full, user["id"])
    await _publish_message(output, conversation, user["id"])
    _notify_peer(
        conversation,
        user,
        output.text,
        output.attachment.kind if output.attachment else None,
    )
    return output


@router.delete("/messages/{message_id}", status_code=204)
async def delete_message(
    message_id: int,
    scope: str = "me",
    user: dict = Depends(get_current_user),
) -> Response:
    row = db.get_chat_message(message_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Сообщение не найдено")
    conversation = _conversation_or_404(row["conversation_id"], user["id"])

    if scope == "me":
        db.hide_chat_message(message_id, user["id"])
        await publish_chat_event(
            [user["id"]],
            {
                "type": "message_deleted",
                "conversation_id": conversation["id"],
                "message_id": message_id,
                "scope": "me",
            },
        )
        return Response(status_code=204)

    if scope != "all":
        raise HTTPException(status_code=400, detail="scope: me или all")
    if row["sender_id"] != user["id"]:
        raise HTTPException(
            status_code=403,
            detail="Удалить у всех можно только своё сообщение",
        )

    attachment = (
        db.get_chat_attachment(row["attachment_id"])
        if row.get("attachment_id")
        else None
    )
    db.delete_chat_message(message_id)
    if attachment is not None:
        chat_media.delete_media(attachment["stored_name"])
    await publish_chat_event(
        [user["id"], _peer_id(conversation, user["id"])],
        {
            "type": "message_deleted",
            "conversation_id": conversation["id"],
            "message_id": message_id,
            "scope": "all",
        },
    )
    return Response(status_code=204)


@router.websocket("/ws")
async def chat_socket(websocket: WebSocket):
    host = websocket.headers.get("host", "")
    allowed = {f"http://{host}", f"https://{host}"}
    if PUBLIC_URL:
        allowed.add(PUBLIC_URL.rstrip("/"))
    origin = websocket.headers.get("origin")
    if origin and origin.rstrip("/") not in allowed:
        await websocket.close(code=4403)
        return

    token = websocket.cookies.get(SESSION_COOKIE)
    user = db.get_user_by_session(hash_token(token)) if token else None
    if user is None:
        await websocket.close(code=4401)
        return

    await manager.connect(user["id"], websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(user["id"], websocket)


@router.get("/media/{attachment_id}")
def media(attachment_id: int, user: dict = Depends(get_current_user)):
    attachment = db.get_chat_attachment(attachment_id)
    if attachment is None:
        raise HTTPException(status_code=404, detail="Файл не найден")
    if (
        db.conversation_for_user(attachment["conversation_id"], user["id"])
        is None
    ):
        raise HTTPException(status_code=404, detail="Файл не найден")

    view_once = bool(attachment.get("view_once"))
    try:
        path = chat_media.media_path(attachment["stored_name"])
    except chat_media.MediaError as exc:
        raise HTTPException(status_code=404, detail="Файл не найден") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Файл не найден")

    if view_once and attachment["sender_id"] != user["id"]:
        if attachment.get("viewed_at") or not db.claim_view_once(
            attachment_id, user["id"]
        ):
            raise HTTPException(status_code=410, detail="Фото уже просмотрено")

    return FileResponse(
        path,
        media_type=attachment["mime"],
        headers={
            "Cache-Control": "no-store"
            if view_once
            else "private, max-age=3600"
        },
    )


@router.post("/media/{attachment_id}/consume", status_code=204)
async def consume_view_once(
    attachment_id: int,
    user: dict = Depends(get_current_user),
) -> Response:
    attachment = db.get_chat_attachment(attachment_id)
    if attachment is None or (
        db.conversation_for_user(attachment["conversation_id"], user["id"])
        is None
    ):
        raise HTTPException(status_code=404, detail="Файл не найден")
    if not attachment.get("view_once"):
        raise HTTPException(status_code=400, detail="Это не одноразовое вложение")
    if attachment["sender_id"] == user["id"]:
        return Response(status_code=204)

    db.delete_chat_message(attachment["message_id"])
    chat_media.delete_media(attachment["stored_name"])
    recipients = [user["id"]]
    conversation = db.get_conversation(attachment["conversation_id"])
    if conversation is not None:
        recipients.append(_peer_id(conversation, user["id"]))
    await publish_chat_event(
        recipients,
        {
            "type": "message_deleted",
            "conversation_id": attachment["conversation_id"],
            "message_id": attachment["message_id"],
            "scope": "all",
        },
    )
    return Response(status_code=204)
