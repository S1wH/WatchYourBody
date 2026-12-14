"""Minimal ClamAV (clamd) INSTREAM client.

No third-party dependency: the protocol is four-byte length-prefixed chunks
followed by a zero-length chunk and a NUL-terminated text response.
"""

from __future__ import annotations

import logging
import socket
import struct

from ..core.config import CLAMAV_HOST, CLAMAV_PORT, CLAMAV_TIMEOUT

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 64 * 1024


class AntivirusError(RuntimeError):
    """The scanner is unavailable or returned an unexpected answer."""


class VirusFound(RuntimeError):
    def __init__(self, signature: str) -> None:
        super().__init__(signature)
        self.signature = signature


def _read_response(sock: socket.socket) -> str:
    chunks: list[bytes] = []
    while True:
        data = sock.recv(1024)
        if not data:
            break
        chunks.append(data)
        if b"\0" in data:
            break
    return b"".join(chunks).split(b"\0", 1)[0].decode("utf-8", "replace").strip()


def _parse_response(text: str) -> None:
    if text.endswith("OK"):
        return
    if text.endswith("FOUND"):
        if ":" in text:
            signature = text.split(":", 1)[1].rsplit("FOUND", 1)[0].strip()
        else:
            signature = "unknown"
        raise VirusFound(signature or "unknown")
    raise AntivirusError(f"ClamAV: {text or 'пустой ответ'}")


def scan_bytes(payload: bytes) -> None:
    """Raise VirusFound for infected input, AntivirusError on scanner errors.

    With no CLAMAV_HOST configured (local development) the scan is skipped
    with a warning. Set CLAMAV_HOST in production.
    """
    if not CLAMAV_HOST:
        logger.warning("ClamAV is not configured; PDF scan skipped")
        return

    try:
        with socket.create_connection(
            (CLAMAV_HOST, CLAMAV_PORT), timeout=CLAMAV_TIMEOUT
        ) as sock:
            sock.settimeout(CLAMAV_TIMEOUT)
            sock.sendall(b"zINSTREAM\0")
            for offset in range(0, len(payload), _CHUNK_SIZE):
                chunk = payload[offset : offset + _CHUNK_SIZE]
                sock.sendall(struct.pack("!I", len(chunk)))
                sock.sendall(chunk)
            sock.sendall(struct.pack("!I", 0))
            response = _read_response(sock)
    except OSError as exc:
        raise AntivirusError("Антивирус недоступен") from exc

    _parse_response(response)
