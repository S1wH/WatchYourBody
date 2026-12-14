from __future__ import annotations

from app.core import auth


def test_password_hash_roundtrip() -> None:
    encoded = auth.hash_password("secret123")
    assert encoded.startswith("scrypt$")
    assert auth.verify_password("secret123", encoded)
    assert not auth.verify_password("wrong", encoded)
    assert not auth.verify_password("secret123", None)


def test_email_validation() -> None:
    assert auth.valid_email("person@example.com")
    assert not auth.valid_email("not-an-email")
    assert not auth.valid_email("a@b")


def test_token_hashing_is_deterministic() -> None:
    assert auth.hash_token("abc") == auth.hash_token("abc")
    assert auth.hash_token("abc") != auth.hash_token("abd")
