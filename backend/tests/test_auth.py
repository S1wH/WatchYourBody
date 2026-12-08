from __future__ import annotations

import base64
import hashlib

from app import auth


def test_password_hash_roundtrip() -> None:
    encoded = auth.hash_password("secret123")
    assert encoded.startswith("scrypt$")
    assert auth.verify_password("secret123", encoded)
    assert not auth.verify_password("wrong", encoded)
    assert not auth.verify_password("secret123", None)


def test_pkce_challenge() -> None:
    verifier = "a" * 64
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert auth.code_challenge(verifier) == expected


def test_email_validation() -> None:
    assert auth.valid_email("person@example.com")
    assert not auth.valid_email("not-an-email")
    assert not auth.valid_email("a@b")


def test_authorize_urls(monkeypatch) -> None:
    monkeypatch.setattr(auth, "GOOGLE_CLIENT_ID", "google-id")
    monkeypatch.setattr(auth, "VK_CLIENT_ID", "vk-id")

    google = auth.build_authorize_url("google", "https://example.com/cb", "state")
    assert "client_id=google-id" in google
    assert "scope=openid+email+profile" in google
    assert "state=state" in google

    vk = auth.build_authorize_url("vk", "https://example.com/cb", "state", "challenge")
    assert "client_id=vk-id" in vk
    assert "code_challenge=challenge" in vk
    assert "code_challenge_method=S256" in vk
    assert "scope=email+vkid.personal_info" in vk
