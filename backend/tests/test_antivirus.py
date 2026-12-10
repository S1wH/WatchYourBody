from __future__ import annotations

import pytest
from app import antivirus


class FakeClient:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    def instream(self, _buffer):
        if self.error:
            raise self.error
        return {"stream": self.result}


def test_scan_is_skipped_without_host(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "")
    antivirus.scan_bytes(b"clean")


def test_scan_ok(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    monkeypatch.setattr(
        antivirus.clamd, "ClamdNetworkSocket", lambda **kwargs: FakeClient(("OK", None))
    )
    antivirus.scan_bytes(b"clean")


def test_scan_finds_virus(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    monkeypatch.setattr(
        antivirus.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeClient(("FOUND", "Eicar-Test-Signature")),
    )
    with pytest.raises(antivirus.VirusFound) as exc:
        antivirus.scan_bytes(b"infected")
    assert exc.value.signature == "Eicar-Test-Signature"


def test_scan_reports_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(antivirus, "CLAMAV_HOST", "localhost")
    monkeypatch.setattr(
        antivirus.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeClient(error=OSError("connection refused")),
    )
    with pytest.raises(antivirus.AntivirusError):
        antivirus.scan_bytes(b"data")
