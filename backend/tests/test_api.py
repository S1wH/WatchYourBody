from __future__ import annotations

import io
import os

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    # Return verification links in API responses instead of sending e-mail.
    monkeypatch.setattr("app.auth_api.DEV_MODE", True)
    # Never touch a real SMTP server from tests, even if .env is configured.
    monkeypatch.setattr(
        "app.auth_api.send_verification_email",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr(
        "app.profile_api.send_verification_email",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr("app.profile_api.DEV_MODE", True)
    with TestClient(app) as test_client:
        yield test_client


def register(
    client: TestClient,
    email: str = "me@example.com",
    password: str = "password123",
    name: str = "Me",
    invite_code: str | None = None,
) -> dict:
    payload: dict = {"email": email, "password": password, "display_name": name}
    if invite_code is not None:
        payload["invite_code"] = invite_code
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def verify(client: TestClient, url: str) -> None:
    token = url.split("#verify=", 1)[1]
    response = client.post("/api/auth/verify-email", json={"token": token})
    assert response.status_code == 200, response.text
    assert "подтверждена" in response.json()["detail"].lower()


def register_and_login(
    client: TestClient,
    email: str = "me@example.com",
    name: str = "Me",
) -> dict:
    result = register(client, email=email, name=name)
    assert result["verification_url"], result
    verify(client, result["verification_url"])
    response = client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    )
    assert response.status_code == 200, response.text
    return response.json()


def sample_values(measured_at: str = "2026-12-08") -> dict:
    return {
        "measured_at": measured_at,
        "weight_kg": 75.7,
        "muscle_mass_kg": 34.7,
        "body_fat_pct": 19.6,
        "body_fat_kg": 14.8,
        "visceral_fat": 5,
        "bmi": 25.6,
        "inbody_score": 81,
        "segments_json": {
            "muscle": {"torso": {"kg": 26.18, "percent": 101.7}},
            "fat": {"torso": {"kg": 7.6, "percent": 184.05}},
        },
    }


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_only_frontend_files_are_served(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/styles.css").status_code == 200
    assert client.get("/theme-init.js").status_code == 200
    assert client.get("/dist/main.js").status_code == 200
    assert client.get("/src/main.ts").status_code == 404
    assert client.get("/package.json").status_code == 404
    assert client.get("/node_modules/typescript/package.json").status_code == 404


def test_auth_flow(client: TestClient) -> None:
    result = register(client)
    assert result["detail"]
    assert client.get("/api/auth/me").status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "me@example.com", "password": "password123"},
    )
    assert blocked.status_code == 403
    assert "подтвердите" in blocked.json()["detail"].lower()

    verify(client, result["verification_url"])
    login = client.post(
        "/api/auth/login",
        json={"email": "me@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    assert login.json()["email"] == "me@example.com"
    assert client.get("/api/auth/me").status_code == 200

    duplicate = client.post(
        "/api/auth/register",
        json={"email": "ME@example.com", "password": "password123"},
    )
    assert duplicate.status_code == 409

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "me@example.com", "password": "wrong-password"},
        ).status_code
        == 401
    )


def test_resend_verification(client: TestClient) -> None:
    result = register(client, email="resend@example.com")
    assert result["verification_url"]
    resent = client.post(
        "/api/auth/resend-verification", json={"email": "resend@example.com"}
    )
    assert resent.status_code == 429  # one minute cooldown
    assert (
        client.post(
            "/api/auth/resend-verification", json={"email": "unknown@example.com"}
        ).status_code
        == 200
    )


def test_providers_shape(client: TestClient) -> None:
    data = client.get("/api/auth/providers").json()
    assert data["email"] is True
    assert isinstance(data["invite_required"], bool)
    assert "google" not in data
    assert "vk" not in data


def test_register_requires_mail_configuration(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.auth_api.DEV_MODE", False)
    monkeypatch.setattr("app.auth_api.SMTP_HOST", "")
    response = client.post(
        "/api/auth/register",
        json={"email": "nobody@example.com", "password": "password123"},
    )
    assert response.status_code == 503


def test_registration_rolls_back_when_mail_fails(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr("app.auth_api.DEV_MODE", False)
    monkeypatch.setattr("app.auth_api.SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(
        "app.auth_api.send_verification_email", lambda *args, **kwargs: False
    )
    response = client.post(
        "/api/auth/register",
        json={"email": "rollback@example.com", "password": "password123"},
    )
    assert response.status_code == 503
    assert db.get_user_by_email("rollback@example.com") is None


def test_invite_code(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.auth_api.INVITE_CODE", "let-me-in")
    payload = {"email": "guest@example.com", "password": "password123"}
    assert client.post("/api/auth/register", json=payload).status_code == 403
    payload["invite_code"] = "let-me-in"
    assert client.post("/api/auth/register", json=payload).status_code == 201


def test_session_endpoint_is_public(client: TestClient) -> None:
    assert client.get("/api/auth/session").json() == {"user": None}


def test_measurements_require_auth(client: TestClient) -> None:
    assert client.get("/api/measurements").status_code == 401
    assert client.get("/api/export/measurements.csv").status_code == 401


def test_empty_history(client: TestClient) -> None:
    register_and_login(client)
    assert client.get("/api/measurements").json() == []
    csv_response = client.get("/api/export/measurements.csv")
    assert csv_response.status_code == 200
    assert "Дата" in csv_response.text
    json_response = client.get("/api/export/measurements.json")
    assert json_response.status_code == 200
    assert json_response.json()["measurements"] == []


def test_delete_missing_measurement(client: TestClient) -> None:
    register_and_login(client)
    assert client.delete("/api/measurements/999").status_code == 404


def test_upload_requires_pdf(client: TestClient) -> None:
    register_and_login(client)
    response = client.post(
        "/api/measurements/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400


def test_users_do_not_see_each_other(client: TestClient) -> None:
    alice = register_and_login(client, "a@example.com", "Alice")
    saved = db.upsert_measurement(alice["id"], sample_values())
    assert len(client.get("/api/measurements").json()) == 1

    other = TestClient(app)
    bob = register_and_login(other, "b@example.com", "Bob")
    assert other.get("/api/measurements").json() == []
    assert other.get(f"/api/measurements/{saved['id']}").status_code == 404
    assert other.delete(f"/api/measurements/{saved['id']}").status_code == 404
    assert alice["id"] != bob["id"]


def test_friends_flow(client: TestClient) -> None:
    alice = register_and_login(client, "alice@example.com", "Alice")
    bob_client = TestClient(app)
    bob = register_and_login(bob_client, "bob@example.com", "Bob")
    carol_client = TestClient(app)
    carol = register_and_login(carol_client, "carol@example.com", "Carol")

    db.upsert_measurement(alice["id"], sample_values())
    db.upsert_measurement(alice["id"], sample_values("2026-11-08"))

    request = bob_client.post(
        "/api/friends/requests", json={"query": alice["friend_code"]}
    )
    assert request.status_code == 201, request.text
    assert request.json()["status"] == "pending"

    incoming = client.get("/api/friends/requests").json()["incoming"]
    assert len(incoming) == 1
    request_id = incoming[0]["request_id"]
    assert client.post(f"/api/friends/requests/{request_id}/accept").status_code == 204

    friends = client.get("/api/friends").json()
    assert [friend["id"] for friend in friends] == [bob["id"]]

    progress = bob_client.get(f"/api/friends/{alice['id']}/progress")
    assert progress.status_code == 200
    payload = progress.json()
    assert payload["friend"]["display_name"] == "Alice"
    assert payload["latest"]["weight_kg"] == 75.7
    assert len(payload["series"]) == 2
    # Only the main metrics are exposed to friends.
    assert "segments" not in payload["latest"]
    assert "water_kg" not in payload["latest"]

    assert carol_client.get(f"/api/friends/{alice['id']}/progress").status_code == 403
    assert client.delete(f"/api/friends/{bob['id']}").status_code == 204
    assert bob_client.get(f"/api/friends/{alice['id']}/progress").status_code == 403
    assert carol["id"] != alice["id"]


def test_profile_sex_and_email(client: TestClient) -> None:
    register_and_login(client)

    sex = client.patch("/api/profile", json={"sex": "female"})
    assert sex.status_code == 200
    assert sex.json()["user"]["sex"] == "female"
    assert client.patch("/api/profile", json={"sex": "other"}).status_code == 400

    assert (
        client.patch("/api/profile", json={"email": "new@example.com"}).status_code
        == 403
    )
    changed = client.patch(
        "/api/profile",
        json={"email": "new@example.com", "current_password": "password123"},
    )
    assert changed.status_code == 200
    data = changed.json()
    assert data["email_changed"] is True
    assert data["user"]["email"] == "new@example.com"
    assert data["user"]["email_verified"] is False
    assert data["verification_url"]

    verify(client, data["verification_url"])
    session = client.get("/api/auth/session").json()["user"]
    assert session["email_verified"] is True
    assert session["sex"] == "female"


def test_avatar_upload(client: TestClient) -> None:
    register_and_login(client)
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 200, 50)).save(buffer, format="PNG")

    response = client.post(
        "/api/profile/avatar",
        files={"file": ("avatar.png", buffer.getvalue(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["avatar_url"].startswith("data:image/jpeg;base64,")

    bad = client.post(
        "/api/profile/avatar",
        files={"file": ("avatar.txt", b"not an image", "text/plain")},
    )
    assert bad.status_code == 400


def test_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in response.headers

    https_response = client.get(
        "/api/health", headers={"x-forwarded-proto": "https"}
    )
    assert "strict-transport-security" in https_response.headers


def test_host_header_allowlist(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200
    response = client.get("/api/health", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_cross_origin_write_is_rejected(client: TestClient) -> None:
    payload = {"email": "origin@example.com", "password": "password123"}
    blocked = client.post(
        "/api/auth/register",
        json=payload,
        headers={"origin": "https://evil.example"},
    )
    assert blocked.status_code == 403

    accepted = client.post(
        "/api/auth/register",
        json=payload,
        headers={"origin": "http://testserver"},
    )
    assert accepted.status_code == 201


def test_login_rate_limit(client: TestClient) -> None:
    payload = {"email": "limit@example.com", "password": "wrong-password"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=payload).status_code == 401
    assert client.post("/api/auth/login", json=payload).status_code == 429


def test_secure_cookie_when_public_url_is_https(
    client: TestClient, monkeypatch
) -> None:
    result = register(client, email="cookie@example.com")
    verify(client, result["verification_url"])
    monkeypatch.setattr("app.auth.PUBLIC_URL", "https://example.com")
    response = client.post(
        "/api/auth/login",
        json={"email": "cookie@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    assert "secure" in response.headers["set-cookie"].lower()


@pytest.mark.skipif(
    not os.getenv("WYB_SAMPLE_PDF"),
    reason="Set WYB_SAMPLE_PDF to a real InBody report to run this test",
)
def test_sex_conflict_requires_confirmation(client: TestClient) -> None:
    user = register_and_login(client)
    assert user["sex"] is None

    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        first = client.post(
            "/api/measurements/upload",
            files={"file": ("inbody.pdf", handle, "application/pdf")},
        )
    assert first.status_code == 201
    first_measurement = first.json()
    assert db.get_user_by_id(user["id"])["sex"] == "male"

    db.set_user_sex(user["id"], "female")
    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        conflict = client.post(
            "/api/measurements/upload",
            files={"file": ("inbody.pdf", handle, "application/pdf")},
        )
    assert conflict.status_code == 409
    detail = conflict.json()["detail"]
    assert detail["code"] == "sex_mismatch"
    assert detail["current_sex"] == "female"
    assert detail["document"]["sex"] == "male"
    assert detail["document"]["age"] == 22
    assert detail["document"]["weight_kg"] == 75.7
    assert detail["document"]["name"] == "Павел"
    assert len(client.get("/api/measurements").json()) == 1
    after_conflict = client.get(
        f"/api/measurements/{first_measurement['id']}"
    ).json()
    assert after_conflict["created_at"] == first_measurement["created_at"]

    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        confirmed = client.post(
            "/api/measurements/upload",
            data={"confirm_sex_change": "true"},
            files={"file": ("inbody.pdf", handle, "application/pdf")},
        )
    assert confirmed.status_code == 201
    assert db.get_user_by_id(user["id"])["sex"] == "male"


@pytest.mark.skipif(
    not os.getenv("WYB_SAMPLE_PDF"),
    reason="Set WYB_SAMPLE_PDF to a real InBody report to run this test",
)
def test_upload_inbody_report(client: TestClient) -> None:
    register_and_login(client)
    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        response = client.post(
            "/api/measurements/upload",
            files={"file": ("inbody.pdf", handle, "application/pdf")},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["weight_kg"] == 75.7
    assert data["segments"]["muscle"]["torso"]["kg"] == 26.18

    listed = client.get("/api/measurements").json()
    assert len(listed) == 1

    assert client.delete(f"/api/measurements/{data['id']}").status_code == 204
    assert client.get("/api/measurements").json() == []
