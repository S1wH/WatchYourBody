"""Validation and storage for chat photos and videos."""

from __future__ import annotations

import io
import os
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ..core.config import CHAT_MEDIA_DIR, CHAT_MEDIA_MAX_BYTES

MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_SIDE = 2000

_VIDEO_TYPES = {
    "video/mp4": "mp4",
    "video/webm": "webm",
    "video/quicktime": "mov",
}

_AUDIO_TYPES = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}


class MediaError(ValueError):
    pass


def _prepare_dir() -> None:
    CHAT_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(CHAT_MEDIA_DIR, 0o700)
        except OSError:
            pass


def save_chat_media(
    payload: bytes,
    mime: str,
    original_name: str | None,
    kind_hint: str | None = None,
) -> dict:
    if len(payload) > CHAT_MEDIA_MAX_BYTES:
        raise MediaError(
            f"Файл больше {CHAT_MEDIA_MAX_BYTES // (1024 * 1024)} МБ"
        )
    if not payload:
        raise MediaError("Файл пустой")

    _prepare_dir()
    safe_name = Path(original_name or "file").name[:255]
    mime = (mime or "").split(";", 1)[0].strip().lower()

    if mime.startswith("image/"):
        return _save_image(payload, safe_name)
    if mime in _VIDEO_TYPES:
        result = _save_video(payload, mime, safe_name)
        if kind_hint == "video_note":
            result["kind"] = "video_note"
        return result
    if mime in _AUDIO_TYPES:
        return _save_audio(payload, mime, safe_name)
    raise MediaError("Можно прикреплять только фото, видео и аудио")


def _save_image(payload: bytes, original_name: str) -> dict:
    try:
        with Image.open(io.BytesIO(payload)) as probe:
            probe.verify()
        with Image.open(io.BytesIO(payload)) as source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise MediaError("Разрешение фото слишком большое (максимум 40 Мп)")
            image = ImageOps.exif_transpose(source)
            if image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            ):
                image = image.convert("RGBA")
            else:
                image = image.convert("RGB")
            image.thumbnail(
                (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE),
                Image.Resampling.LANCZOS,
            )
            width, height = image.size
            buffer = io.BytesIO()
            image.save(buffer, format="WEBP", quality=85, method=6)
    except MediaError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise MediaError("Не удалось прочитать изображение") from exc

    stored_name = f"{uuid.uuid4().hex}.webp"
    path = CHAT_MEDIA_DIR / stored_name
    path.write_bytes(buffer.getvalue())
    _private_file(path)
    return {
        "kind": "image",
        "mime": "image/webp",
        "original_name": original_name,
        "size_bytes": path.stat().st_size,
        "width": width,
        "height": height,
        "stored_name": stored_name,
    }


def _save_video(payload: bytes, mime: str, original_name: str) -> dict:
    if mime in {"video/mp4", "video/quicktime"}:
        if len(payload) < 12 or payload[4:8] != b"ftyp":
            raise MediaError("Файл не похож на MP4/MOV-видео")
    elif mime == "video/webm":
        if not payload.startswith(b"\x1a\x45\xdf\xa3"):
            raise MediaError("Файл не похож на WebM-видео")

    extension = _VIDEO_TYPES[mime]
    stored_name = f"{uuid.uuid4().hex}.{extension}"
    path = CHAT_MEDIA_DIR / stored_name
    path.write_bytes(payload)
    _private_file(path)
    return {
        "kind": "video",
        "mime": mime,
        "original_name": original_name,
        "size_bytes": len(payload),
        "width": None,
        "height": None,
        "stored_name": stored_name,
    }


def _save_audio(payload: bytes, mime: str, original_name: str) -> dict:
    if mime == "audio/webm" and not payload.startswith(b"\x1a\x45\xdf\xa3"):
        raise MediaError("Файл не похож на WebM-аудио")
    if mime == "audio/ogg" and not payload.startswith(b"OggS"):
        raise MediaError("Файл не похож на OGG-аудио")
    if mime == "audio/mp4" and (len(payload) < 12 or payload[4:8] != b"ftyp"):
        raise MediaError("Файл не похож на MP4-аудио")
    if mime == "audio/mpeg" and not (
        payload.startswith(b"ID3") or payload[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}
    ):
        raise MediaError("Файл не похож на MP3")
    if mime in {"audio/wav", "audio/x-wav"} and not (
        payload.startswith(b"RIFF") and payload[8:12] == b"WAVE"
    ):
        raise MediaError("Файл не похож на WAV")

    extension = _AUDIO_TYPES[mime]
    stored_name = f"{uuid.uuid4().hex}.{extension}"
    path = CHAT_MEDIA_DIR / stored_name
    path.write_bytes(payload)
    _private_file(path)
    return {
        "kind": "audio",
        "mime": mime,
        "original_name": original_name,
        "size_bytes": len(payload),
        "width": None,
        "height": None,
        "stored_name": stored_name,
    }


def _private_file(path: Path) -> None:
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def media_path(stored_name: str) -> Path:
    base = CHAT_MEDIA_DIR.resolve()
    path = (CHAT_MEDIA_DIR / stored_name).resolve()
    if base != path.parent:
        raise MediaError("Некорректный путь к файлу")
    return path


def delete_media(stored_name: str) -> None:
    try:
        media_path(stored_name).unlink(missing_ok=True)
    except MediaError:
        pass
