"""ClamAV scanning for uploaded PDFs."""

from __future__ import annotations

import io
import logging

import clamd

from .config import CLAMAV_HOST, CLAMAV_PORT, CLAMAV_TIMEOUT

logger = logging.getLogger(__name__)


class AntivirusError(RuntimeError):
    """The scanner is unavailable or returned an unexpected answer."""


class VirusFound(RuntimeError):
    def __init__(self, signature: str) -> None:
        super().__init__(signature)
        self.signature = signature


def scan_bytes(payload: bytes) -> None:
    """Raise VirusFound for infected input, AntivirusError on scanner errors.

    With no CLAMAV_HOST configured (local development) the scan is skipped
    with a warning. Set CLAMAV_HOST in production.
    """
    if not CLAMAV_HOST:
        logger.warning("ClamAV is not configured; PDF scan skipped")
        return

    client = clamd.ClamdNetworkSocket(
        host=CLAMAV_HOST,
        port=CLAMAV_PORT,
        timeout=CLAMAV_TIMEOUT,
    )
    try:
        result = client.instream(io.BytesIO(payload))
    except Exception as exc:  # noqa: BLE001 - clamd raises several socket errors
        raise AntivirusError("Антивирус недоступен") from exc

    if not result:
        raise AntivirusError("Антивирус вернул пустой ответ")
    status, reason = next(iter(result.values()))
    if status == "OK":
        return
    if status == "FOUND":
        raise VirusFound(reason or "unknown")
    raise AntivirusError(f"Антивирус вернул статус {status}")
