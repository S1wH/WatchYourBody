from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client


def register(
    client: TestClient,
    email: str = "me@example.com",
    password: str = "password123",
    name: str = "Me",
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": name},
    )
    assert response.status_code == 201, response.text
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


def test_auth_flow(client: TestClient) -> None:
    user = register(client)
    assert user["email"] == "me@example.com"
    assert user["has_password"] is True

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]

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
    login = client.post(
        "/api/auth/login",
        json={"email": "me@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_providers_shape(client: TestClient) -> None:
    data = client.get("/api/auth/providers").json()
    assert data["email"] is True
    assert isinstance(data["google"], bool)
    assert isinstance(data["vk"], bool)
    assert isinstance(data["invite_required"], bool)


def test_invite_code(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.auth_api.INVITE_CODE", "let-me-in")
    payload = {"email": "guest@example.com", "password": "password123"}
    assert client.post("/api/auth/register", json=payload).status_code == 403
    payload["invite_code"] = "let-me-in"
    assert client.post("/api/auth/register", json=payload).status_code == 201


def test_session_endpoint_is_public(client: TestClient) -> None:
    assert client.get("/api/auth/session").json() == {"user": None}


def test_oauth_callback_rejects_bad_state(client: TestClient) -> None:
    response = client.get(
        "/api/auth/oauth/google/callback?code=x&state=y", follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/?auth_error=state_mismatch"


def test_oauth_start_when_not_configured(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.auth_api.provider_configured", lambda provider: False)
    assert client.get("/api/auth/oauth/google/start").status_code == 503


def test_oauth_start_when_configured(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.auth_api.provider_configured", lambda provider: True)
    monkeypatch.setattr(
        "app.auth_api.build_authorize_url",
        lambda *args, **kwargs: "https://provider.example/authorize",
    )
    response = client.get("/api/auth/oauth/google/start", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == "https://provider.example/authorize"
    assert "wyb_oauth_state" in response.cookies


def test_oauth_callback_signs_in(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        "app.auth_api.fetch_oauth_profile",
        lambda *args, **kwargs: {
            "provider": "google",
            "subject": "google-sub-1",
            "email": "oauth@example.com",
            "display_name": "OAuth User",
            "avatar_url": None,
        },
    )
    client.cookies.set("wyb_oauth_state", "state-1")
    response = client.get(
        "/api/auth/oauth/google/callback?code=code-1&state=state-1",
        follow_redirects=False,
    )
    assert response.status_code == 303
    session = client.get("/api/auth/session").json()
    assert session["user"]["email"] == "oauth@example.com"
    assert session["user"]["has_password"] is False


def test_measurements_require_auth(client: TestClient) -> None:
    assert client.get("/api/measurements").status_code == 401
    assert client.get("/api/export/measurements.csv").status_code == 401


def test_empty_history(client: TestClient) -> None:
    register(client)
    assert client.get("/api/measurements").json() == []
    csv_response = client.get("/api/export/measurements.csv")
    assert csv_response.status_code == 200
    assert "Дата" in csv_response.text
    json_response = client.get("/api/export/measurements.json")
    assert json_response.status_code == 200
    assert json_response.json()["measurements"] == []


def test_delete_missing_measurement(client: TestClient) -> None:
    register(client)
    assert client.delete("/api/measurements/999").status_code == 404


def test_upload_requires_pdf(client: TestClient) -> None:
    register(client)
    response = client.post(
        "/api/measurements/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400


def test_users_do_not_see_each_other(client: TestClient) -> None:
    user_a = register(client, "a@example.com", name="Alice")
    saved = db.upsert_measurement(user_a["id"], sample_values())
    assert len(client.get("/api/measurements").json()) == 1

    other = TestClient(app)
    user_b = register(other, "b@example.com", name="Bob")
    assert other.get("/api/measurements").json() == []
    assert other.get(f"/api/measurements/{saved['id']}").status_code == 404
    assert other.delete(f"/api/measurements/{saved['id']}").status_code == 404
    assert user_a["id"] != user_b["id"]


def test_friends_flow(client: TestClient) -> None:
    alice = register(client, "alice@example.com", name="Alice")
    bob_client = TestClient(app)
    bob = register(bob_client, "bob@example.com", name="Bob")
    carol_client = TestClient(app)
    carol = register(carol_client, "carol@example.com", name="Carol")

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


@pytest.mark.skipif(
    not os.getenv("WYB_SAMPLE_PDF"),
    reason="Set WYB_SAMPLE_PDF to a real InBody report to run this test",
)
def test_upload_inbody_report(client: TestClient) -> None:
    register(client)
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
