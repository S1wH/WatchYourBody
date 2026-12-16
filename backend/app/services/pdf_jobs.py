"""Background PDF import: file storage, antivirus scan, parsing and job state."""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from pathlib import Path

from .. import db
from ..core.config import UPLOAD_DIR
from .antivirus import AntivirusError, VirusFound, scan_bytes
from .notifications import notify_new_report
from .pdf_parser import InBodyParseError, parse_inbody_pdf

logger = logging.getLogger(__name__)


class QueueUnavailable(RuntimeError):
    """Redis/Celery is not reachable."""


def _prepare_upload_dir() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(UPLOAD_DIR, 0o700)
        except OSError:
            pass


def _cleanup_old_uploads(max_age_seconds: int = 24 * 3600) -> None:
    now = time.time()
    for file in UPLOAD_DIR.glob("*.pdf"):
        try:
            if now - file.stat().st_mtime > max_age_seconds:
                file.unlink()
        except OSError:
            pass


def save_upload(payload: bytes) -> Path:
    _prepare_upload_dir()
    _cleanup_old_uploads()
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"
    path.write_bytes(payload)
    if os.name == "posix":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return path


def enqueue_pdf(
    user_id: int,
    filename: str,
    payload: bytes,
    confirm_sex_change: bool,
) -> dict:
    path = save_upload(payload)
    job_id = uuid.uuid4().hex
    job = db.create_pdf_job(
        job_id,
        user_id,
        confirm_sex_change,
        source_filename=filename,
        file_path=str(path),
    )
    try:
        from ..worker.tasks import process_pdf

        process_pdf.delay(job_id)
    except Exception as exc:  # noqa: BLE001 - broker errors vary by transport
        logger.warning("Could not enqueue PDF job: %s", exc)
        db.update_pdf_job(
            job_id,
            status="error",
            error="Очередь обработки недоступна. Попробуйте позже.",
            error_code="queue_unavailable",
        )
        path.unlink(missing_ok=True)
        raise QueueUnavailable from exc
    return db.get_pdf_job(job_id) or job


def process_pdf_job(job_id: str) -> None:
    job = db.get_pdf_job(job_id)
    if job is None or job["status"] != "pending":
        return

    db.update_pdf_job(job_id, status="running")
    path = Path(job["file_path"]) if job.get("file_path") else None
    try:
        if path is None or not path.is_file():
            raise FileNotFoundError("uploaded PDF is missing")
        payload = path.read_bytes()
        scan_bytes(payload)

        parsed = parse_inbody_pdf(payload)
        user = db.get_user_by_id(job["user_id"])
        if user is None:
            raise LookupError("user no longer exists")

        if (
            parsed.sex
            and user.get("sex")
            and parsed.sex != user["sex"]
            and not job["confirm_sex_change"]
        ):
            details = {
                "code": "sex_mismatch",
                "message": (
                    "В документе указан другой пол, чем в профиле. "
                    "Проверьте, что выбрали правильный отчёт."
                ),
                "current_sex": user["sex"],
                "document": {
                    "name": parsed.name,
                    "sex": parsed.sex,
                    "age": parsed.age,
                    "weight_kg": parsed.weight_kg,
                    "measured_at": parsed.measured_at.isoformat(),
                },
            }
            db.update_pdf_job(
                job_id,
                status="confirmation",
                error=str(details["message"]),
                error_code="sex_mismatch",
                error_details=json.dumps(details, ensure_ascii=False),
            )
            return

        if parsed.sex and (not user.get("sex") or job["confirm_sex_change"]):
            db.set_user_sex(user["id"], parsed.sex)

        values = parsed.to_db_values()
        values["source_filename"] = job.get("source_filename")
        measurement = db.upsert_measurement(user["id"], values)
        db.update_pdf_job(
            job_id,
            status="done",
            measurement_id=measurement["id"],
            error=None,
            error_code=None,
            error_details=None,
        )
        try:
            notify_new_report(user["id"])
        except Exception:  # noqa: BLE001 - notifications must not break the import
            logger.exception("Could not notify friends about a new report")
    except VirusFound as exc:
        db.update_pdf_job(
            job_id,
            status="error",
            error=f"Файл не прошёл проверку антивируса: {exc.signature}",
            error_code="virus_found",
        )
    except AntivirusError:
        db.update_pdf_job(
            job_id,
            status="error",
            error="Антивирус недоступен. Попробуйте позже.",
            error_code="antivirus_unavailable",
        )
    except InBodyParseError as exc:
        db.update_pdf_job(
            job_id,
            status="error",
            error=str(exc),
            error_code="parse_error",
        )
    except Exception:  # noqa: BLE001 - job must never stay "running"
        logger.exception("PDF job %s failed", job_id)
        db.update_pdf_job(
            job_id,
            status="error",
            error="Не удалось обработать отчёт. Попробуйте ещё раз.",
            error_code="internal_error",
        )
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
