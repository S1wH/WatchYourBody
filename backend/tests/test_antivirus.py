from __future__ import annotations

import struct

import pytest
from app.services import antivirus


class FakeSocket:
    def __init__(self, response: bytes):
        self.response = response
        self.sent = b""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def settimeout(self, _value):
        pass

    def sendall(self, data: bytes):
        self.sent += data

    def recv(self, size: int) -> bytes:
        data, self.response = self.response[:size], self.response[size:]
        return data


def test_scan_is_skipped_without_host(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "")
    antivirus.scan_bytes(b"clean")


def test_scan_sends_instream_and_accepts_ok(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    fake = FakeSocket(b"stream: OK\0")
    monkeypatch.setattr(
        antivirus.socket, "create_connection", lambda *args, **kwargs: fake
    )

    antivirus.scan_bytes(b"%PDF-1.4 test")

    assert fake.sent.startswith(b"zINSTREAM\0")
    assert struct.pack("!I", len(b"%PDF-1.4 test")) in fake.sent
    assert fake.sent.endswith(struct.pack("!I", 0))


def test_scan_finds_virus(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    fake = FakeSocket(b"stream: Eicar-Test-Signature FOUND\0")
    monkeypatch.setattr(
        antivirus.socket, "create_connection", lambda *args, **kwargs: fake
    )

    with pytest.raises(antivirus.VirusFound) as exc:
        antivirus.scan_bytes(b"infected")
    assert exc.value.signature == "Eicar-Test-Signature"


def test_scan_reports_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")

    def refuse(*args, **kwargs):
        raise OSError("connection refused")

    monkeypatch.setattr(antivirus.socket, "create_connection", refuse)
    with pytest.raises(antivirus.AntivirusError):
        antivirus.scan_bytes(b"data")


def test_scan_rejects_unexpected_response(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    fake = FakeSocket(b"INSTREAM size limit exceeded. ERROR\0")
    monkeypatch.setattr(
        antivirus.socket, "create_connection", lambda *args, **kwargs: fake
    )
    with pytest.raises(antivirus.AntivirusError):
        antivirus.scan_bytes(b"data")
