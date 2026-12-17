from __future__ import annotations

import io
import os

import pytest
from app import db
from app.main import app
from app.worker.celery_app import celery
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    # Return verification links in API responses instead of sending e-mail.
    monkeypatch.setattr("app.api.auth.DEV_MODE", True)
    # Never touch a real SMTP server from tests, even if .env is configured.
    monkeypatch.setattr(
        "app.api.auth.send_verification_email",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr(
        "app.api.profile.send_verification_email",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr("app.api.profile.DEV_MODE", True)
    monkeypatch.setattr("app.services.pdf_jobs.UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr("app.services.chat_media.CHAT_MEDIA_DIR", tmp_path / "chat_media")
    # No Redis listener in tests: local WebSocket fan-out is enough.
    monkeypatch.setattr("app.main.start_realtime", lambda: None)
    # Run Celery tasks in-process instead of needing a Redis worker.
    celery.conf.task_always_eager = True
    celery.conf.task_eager_propagates = False
    with TestClient(app) as test_client:
        yield test_client
    celery.conf.task_always_eager = False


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
    register(client, email=email, name=name)
    # DEV_MODE signs the new account in immediately, so the session cookie
    # from /api/auth/register is already set on the client.
    response = client.get("/api/auth/me")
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
    for path in ("/api/health", "/health"):
        response = client.get(path)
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
    assert result["auto_login"] is True
    assert result["email_sent"] is False
    assert result["verification_url"] is None

    # DEV_MODE: the account is verified and signed in right after register.
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "me@example.com"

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
    assert login.json()["email"] == "me@example.com"


def test_email_verification_flow(client: TestClient, monkeypatch) -> None:
    # Outside DEV_MODE registration must still verify the address by e-mail.
    monkeypatch.setattr("app.api.auth.DEV_MODE", False)
    monkeypatch.setattr("app.api.auth.SMTP_HOST", "smtp.example.com")
    sent_urls: list[str] = []

    def fake_send(_to: str, _name: str, url: str) -> bool:
        sent_urls.append(url)
        return True

    monkeypatch.setattr("app.api.auth.send_verification_email", fake_send)

    result = register(client)
    assert result["auto_login"] is False
    assert result["verification_url"] is None
    assert client.get("/api/auth/me").status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "me@example.com", "password": "password123"},
    )
    assert blocked.status_code == 403
    assert "подтвердите" in blocked.json()["detail"].lower()

    cooldown = client.post(
        "/api/auth/resend-verification", json={"email": "me@example.com"}
    )
    assert cooldown.status_code == 429

    verify(client, sent_urls[-1])
    login = client.post(
        "/api/auth/login",
        json={"email": "me@example.com", "password": "password123"},
    )
    assert login.status_code == 200


def test_dev_mode_never_touches_smtp(monkeypatch) -> None:
    from app.services import mailer

    monkeypatch.setattr(mailer, "DEV_MODE", True)
    monkeypatch.setattr(mailer, "SMTP_HOST", "smtp.example.com")

    def explode(*_args, **_kwargs):
        raise AssertionError("SMTP must not be used in DEV_MODE")

    monkeypatch.setattr(mailer.smtplib, "SMTP", explode)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", explode)
    assert mailer.send_email("dev@example.com", "subject", "text") is False


def test_resend_verification(client: TestClient) -> None:
    register(client, email="resend@example.com")
    # DEV_MODE accounts are verified immediately, so resend stays generic.
    resent = client.post(
        "/api/auth/resend-verification", json={"email": "resend@example.com"}
    )
    assert resent.status_code == 200
    assert resent.json()["email_sent"] is False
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
    monkeypatch.setattr("app.api.auth.DEV_MODE", False)
    monkeypatch.setattr("app.api.auth.SMTP_HOST", "")
    response = client.post(
        "/api/auth/register",
        json={"email": "nobody@example.com", "password": "password123"},
    )
    assert response.status_code == 503


def test_registration_rolls_back_when_mail_fails(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr("app.api.auth.DEV_MODE", False)
    monkeypatch.setattr("app.api.auth.SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(
        "app.api.auth.send_verification_email", lambda *args, **kwargs: False
    )
    response = client.post(
        "/api/auth/register",
        json={"email": "rollback@example.com", "password": "password123"},
    )
    assert response.status_code == 503
    assert db.get_user_by_email("rollback@example.com") is None


def test_invite_code(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr("app.api.auth.INVITE_CODE", "let-me-in")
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


def test_chat_flow(client: TestClient) -> None:
    alice = register_and_login(client, "alice@example.com", "Alice")
    bob_client = TestClient(app)
    bob = register_and_login(bob_client, "bob@example.com", "Bob")
    carol_client = TestClient(app)
    register_and_login(carol_client, "carol@example.com", "Carol")

    assert (
        client.post(
            "/api/chats/conversations", json={"friend_id": bob["id"]}
        ).status_code
        == 403
    )

    bob_client.post(
        "/api/friends/requests", json={"query": alice["friend_code"]}
    )
    request_id = client.get("/api/friends/requests").json()["incoming"][0][
        "request_id"
    ]
    client.post(f"/api/friends/requests/{request_id}/accept")

    created = client.post(
        "/api/chats/conversations", json={"friend_id": bob["id"]}
    )
    assert created.status_code == 200
    conversation = created.json()
    assert conversation["peer"]["id"] == bob["id"]
    again = client.post(
        "/api/chats/conversations", json={"friend_id": bob["id"]}
    )
    assert again.json()["id"] == conversation["id"]

    sent = client.post(
        f"/api/chats/conversations/{conversation['id']}/messages",
        json={"text": "Привет 👋"},
    )
    assert sent.status_code == 201
    assert sent.json()["mine"] is True

    bob_list = bob_client.get("/api/chats/conversations").json()
    assert bob_list[0]["unread"] == 1
    assert bob_list[0]["last_message"] == "Привет 👋"

    page = bob_client.get(
        f"/api/chats/conversations/{conversation['id']}/messages"
    ).json()
    assert len(page["messages"]) == 1
    assert page["messages"][0]["mine"] is False
    assert bob_client.get("/api/chats/conversations").json()[0]["unread"] == 0

    edited = client.patch(
        f"/api/chats/messages/{sent.json()['id']}",
        json={"text": "Привет, изменено"},
    )
    assert edited.status_code == 200
    assert edited.json()["text"] == "Привет, изменено"
    assert edited.json()["edited_at"]
    assert (
        bob_client.patch(
            f"/api/chats/messages/{sent.json()['id']}",
            json={"text": "чужая правка"},
        ).status_code
        == 404
    )

    reply = bob_client.post(
        f"/api/chats/conversations/{conversation['id']}/messages",
        json={"text": "Привет!"},
    )
    assert reply.status_code == 201

    image_buffer = io.BytesIO()
    Image.new("RGB", (80, 60), (200, 100, 50)).save(image_buffer, format="PNG")
    media = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        files={"file": ("photo.png", image_buffer.getvalue(), "image/png")},
        data={"text": "Фото"},
    )
    assert media.status_code == 201, media.text
    attachment = media.json()["attachment"]
    assert attachment["kind"] == "image"
    media_response = bob_client.get(attachment["url"])
    assert media_response.status_code == 200
    assert media_response.headers["content-type"].startswith("image/webp")
    assert carol_client.get(attachment["url"]).status_code == 404

    video = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        files={
            "file": (
                "clip.mp4",
                b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32,
                "video/mp4",
            )
        },
    )
    assert video.status_code == 201, video.text
    assert video.json()["attachment"]["kind"] == "video"

    note = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        data={"kind": "video_note"},
        files={
            "file": (
                "note.webm",
                b"\x1a\x45\xdf\xa3" + b"\x00" * 32,
                "video/webm;codecs=vp9,opus",
            )
        },
    )
    assert note.status_code == 201, note.text
    assert note.json()["attachment"]["kind"] == "video_note"

    voice = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        files={
            "file": (
                "voice.webm",
                b"\x1a\x45\xdf\xa3" + b"\x00" * 32,
                "audio/webm;codecs=opus",
            )
        },
    )
    assert voice.status_code == 201, voice.text
    assert voice.json()["attachment"]["kind"] == "audio"

    bad = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400
    assert (
        carol_client.get(
            f"/api/chats/conversations/{conversation['id']}/messages"
        ).status_code
        == 404
    )


def test_chat_message_deletion_and_view_once(client: TestClient) -> None:
    alice = register_and_login(client, "del-alice@example.com", "Alice")
    bob_client = TestClient(app)
    bob = register_and_login(bob_client, "del-bob@example.com", "Bob")

    bob_client.post("/api/friends/requests", json={"query": alice["friend_code"]})
    request_id = client.get("/api/friends/requests").json()["incoming"][0][
        "request_id"
    ]
    client.post(f"/api/friends/requests/{request_id}/accept")
    conversation = client.post(
        "/api/chats/conversations", json={"friend_id": bob["id"]}
    ).json()
    chat_url = f"/api/chats/conversations/{conversation['id']}/messages"

    sent = client.post(chat_url, json={"text": "Удалю у всех"}).json()

    # Delete for me: hidden only for Bob.
    assert (
        bob_client.delete(f"/api/chats/messages/{sent['id']}?scope=me").status_code
        == 204
    )
    bob_messages = bob_client.get(chat_url).json()["messages"]
    assert all(item["id"] != sent["id"] for item in bob_messages)
    alice_messages = client.get(chat_url).json()["messages"]
    assert any(item["id"] == sent["id"] for item in alice_messages)
    # Only the sender may delete for everyone.
    assert (
        bob_client.delete(f"/api/chats/messages/{sent['id']}?scope=all").status_code
        == 403
    )
    assert (
        client.delete(f"/api/chats/messages/{sent['id']}?scope=all").status_code
        == 204
    )
    assert all(
        item["id"] != sent["id"]
        for item in client.get(chat_url).json()["messages"]
    )
    assert all(
        item["id"] != sent["id"]
        for item in bob_client.get(chat_url).json()["messages"]
    )

    # One-time image: sender can look as many times as they want, recipient once.
    image_buffer = io.BytesIO()
    Image.new("RGB", (40, 30), (90, 120, 200)).save(image_buffer, format="PNG")
    once = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        data={"view_once": "true"},
        files={"file": ("once.png", image_buffer.getvalue(), "image/png")},
    )
    assert once.status_code == 201, once.text
    message = once.json()
    attachment = message["attachment"]
    assert attachment["view_once"] is True

    assert client.get(attachment["url"]).status_code == 200
    assert client.get(attachment["url"]).status_code == 200
    opened = bob_client.get(attachment["url"])
    assert opened.status_code == 200
    assert opened.headers["cache-control"] == "no-store"
    assert bob_client.get(attachment["url"]).status_code == 410

    assert bob_client.post(f"{attachment['url']}/consume").status_code == 204
    assert bob_client.get(attachment["url"]).status_code == 404
    assert all(
        item["id"] != message["id"]
        for item in client.get(chat_url).json()["messages"]
    )
    assert all(
        item["id"] != message["id"]
        for item in bob_client.get(chat_url).json()["messages"]
    )

    not_image = client.post(
        f"/api/chats/conversations/{conversation['id']}/media",
        data={"view_once": "true"},
        files={
            "file": (
                "clip.mp4",
                b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 32,
                "video/mp4",
            )
        },
    )
    assert not_image.status_code == 400


def test_chat_websocket_delivers_message(client: TestClient) -> None:
    alice = register_and_login(client, "ws-alice@example.com", "Alice")
    bob_client = TestClient(app)
    bob = register_and_login(bob_client, "ws-bob@example.com", "Bob")

    bob_client.post(
        "/api/friends/requests", json={"query": alice["friend_code"]}
    )
    request_id = client.get("/api/friends/requests").json()["incoming"][0][
        "request_id"
    ]
    client.post(f"/api/friends/requests/{request_id}/accept")

    conversation = client.post(
        "/api/chats/conversations", json={"friend_id": bob["id"]}
    ).json()

    with bob_client.websocket_connect("/api/chats/ws") as websocket:
        sent = client.post(
            f"/api/chats/conversations/{conversation['id']}/messages",
            json={"text": "ping"},
        )
        assert sent.status_code == 201
        event = websocket.receive_json()

    assert event["type"] == "message"
    assert event["conversation_id"] == conversation["id"]
    assert event["message"]["text"] == "ping"
    assert event["message"]["sender_name"] == "Alice"


def test_password_reset_flow(client: TestClient, monkeypatch) -> None:
    register_and_login(client, "reset@example.com", "Reset")
    monkeypatch.setattr(
        "app.api.auth.send_password_reset_email", lambda *args, **kwargs: False
    )

    response = client.post(
        "/api/auth/forgot-password", json={"email": "reset@example.com"}
    )
    assert response.status_code == 200
    reset_url = response.json()["verification_url"]
    assert reset_url
    token = reset_url.split("#reset=", 1)[1]

    assert client.get("/api/auth/me").status_code == 200
    reset = client.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "newpassword123"},
    )
    assert reset.status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    assert (
        client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "password123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "newpassword123"},
        ).status_code
        == 200
    )


def test_login_journal_records_events(client: TestClient) -> None:
    register_and_login(client, "journal@example.com", "Journal")
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/login",
        json={"email": "journal@example.com", "password": "wrong"},
    )
    client.post(
        "/api/auth/login",
        json={"email": "journal@example.com", "password": "password123"},
    )

    events = db.list_login_events(limit=10)
    assert any(event["success"] and event["reason"] == "ok" for event in events)
    assert any(
        not event["success"] and event["reason"] == "bad_password"
        for event in events
    )


def test_admin_panel(client: TestClient, monkeypatch) -> None:
    admin = register_and_login(client, "admin@example.com", "Admin")
    db.set_admin(admin["id"], True)

    target_client = TestClient(app)
    target = register_and_login(target_client, "target@example.com", "Target")

    assert target_client.get("/api/admin/users").status_code == 403

    found = client.get("/api/admin/users", params={"query": "target"}).json()
    assert any(item["id"] == target["id"] for item in found)

    details = client.get(f"/api/admin/users/{target['id']}")
    assert details.status_code == 200
    assert details.json()["user"]["email"] == "target@example.com"
    assert len(details.json()["sessions"]) == 1

    terminated = client.post(f"/api/admin/users/{target['id']}/logout-all")
    assert terminated.status_code == 200
    assert terminated.json()["sessions_terminated"] == 1
    assert target_client.get("/api/auth/me").status_code == 401

    monkeypatch.setattr(
        "app.api.admin.send_password_reset_email", lambda *args, **kwargs: False
    )
    monkeypatch.setattr("app.api.admin.DEV_MODE", True)
    reset = client.post(f"/api/admin/users/{target['id']}/reset-password")
    assert reset.status_code == 200
    assert reset.json()["verification_url"]

    promoted = client.patch(
        f"/api/admin/users/{target['id']}/admin", json={"is_admin": True}
    )
    assert promoted.status_code == 200
    assert promoted.json()["is_admin"] is True

    assert (
        client.patch(
            f"/api/admin/users/{admin['id']}/admin", json={"is_admin": False}
        ).status_code
        == 400
    )

    journal = client.get("/api/admin/logins")
    assert journal.status_code == 200
    assert isinstance(journal.json(), list)


def test_antivirus_blocks_infected_pdf(client: TestClient, monkeypatch) -> None:
    from app.services.antivirus import VirusFound

    register_and_login(client)

    def infected(_payload: bytes) -> None:
        raise VirusFound("Eicar-Test-Signature")

    monkeypatch.setattr("app.services.pdf_jobs.scan_bytes", infected)
    response = client.post(
        "/api/measurements/upload",
        files={"file": ("infected.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "error"
    assert job["error_code"] == "virus_found"
    assert "Eicar" in job["error"]
    assert client.get("/api/measurements").json() == []


def test_antivirus_unavailable_fails_the_job(client: TestClient, monkeypatch) -> None:
    from app.services.antivirus import AntivirusError

    register_and_login(client)

    def unavailable(_payload: bytes) -> None:
        raise AntivirusError("down")

    monkeypatch.setattr("app.services.pdf_jobs.scan_bytes", unavailable)
    response = client.post(
        "/api/measurements/upload",
        files={"file": ("scan.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert response.status_code == 202
    assert response.json()["error_code"] == "antivirus_unavailable"


def test_queue_unavailable(client: TestClient, monkeypatch) -> None:
    register_and_login(client)
    from app.worker.tasks import process_pdf

    def broken_delay(*args, **kwargs):
        raise RuntimeError("redis is down")

    monkeypatch.setattr(process_pdf, "delay", broken_delay)
    response = client.post(
        "/api/measurements/upload",
        files={"file": ("queue.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
    )
    assert response.status_code == 503


def test_profile_sex_and_email(client: TestClient) -> None:
    register_and_login(client)

    sex = client.patch("/api/profile", json={"sex": "female"})
    assert sex.status_code == 200
    assert sex.json()["user"]["sex"] == "female"
    assert client.patch("/api/profile", json={"sex": "other"}).status_code == 400

    born = client.patch("/api/profile", json={"birth_date": "1990-05-17"})
    assert born.status_code == 200
    assert born.json()["user"]["birth_date"] == "1990-05-17"
    assert (
        client.patch("/api/profile", json={"birth_date": "17.05.1990"}).status_code
        == 400
    )
    assert (
        client.patch("/api/profile", json={"birth_date": "2999-01-01"}).status_code
        == 400
    )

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
    assert session["birth_date"] == "1990-05-17"

    cleared = client.patch("/api/profile", json={"birth_date": ""})
    assert cleared.status_code == 200
    assert cleared.json()["user"]["birth_date"] is None


def test_partner_and_goals(client: TestClient) -> None:
    alice = register_and_login(client, "pair-a@example.com", "Alice")
    bob_client = TestClient(app)
    bob = register_and_login(bob_client, "pair-b@example.com", "Bob")

    assert (
        client.put(
            "/api/friends/partner", json={"friend_id": bob["id"]}
        ).status_code
        == 403
    )

    bob_client.post("/api/friends/requests", json={"query": alice["friend_code"]})
    request_id = client.get("/api/friends/requests").json()["incoming"][0][
        "request_id"
    ]
    client.post(f"/api/friends/requests/{request_id}/accept")

    chosen = client.put("/api/friends/partner", json={"friend_id": bob["id"]})
    assert chosen.status_code == 200
    assert chosen.json()["partner_id"] == bob["id"]
    assert client.get("/api/auth/me").json()["partner_id"] == bob["id"]
    cleared = client.put("/api/friends/partner", json={"friend_id": None})
    assert cleared.status_code == 200
    assert cleared.json()["partner_id"] is None

    goals = client.put(
        "/api/profile/goals",
        json={"weight_kg": 70.5, "body_fat_pct": 18, "muscle_mass_kg": 36},
    )
    assert goals.status_code == 200
    body = goals.json()
    assert body["goal_weight_kg"] == 70.5
    assert body["goal_body_fat_pct"] == 18
    assert body["goal_muscle_mass_kg"] == 36
    assert (
        client.put("/api/profile/goals", json={"weight_kg": -1}).status_code == 422
    )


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


def test_large_avatar_is_accepted(client: TestClient) -> None:
    register_and_login(client)
    noise = os.urandom(1000 * 1000 * 3)
    image = Image.frombytes("RGB", (1000, 1000), noise)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    payload = buffer.getvalue()
    assert len(payload) > 2 * 1024 * 1024  # the old limit

    response = client.post(
        "/api/profile/avatar",
        files={"file": ("large.png", payload, "image/png")},
    )
    assert response.status_code == 200, response.text


def test_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert "camera=(self)" in response.headers["permissions-policy"]
    assert "microphone=(self)" in response.headers["permissions-policy"]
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
    register(client, email="cookie@example.com")
    monkeypatch.setattr("app.core.auth.PUBLIC_URL", "https://example.com")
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
    assert first.status_code == 202
    first_job = first.json()
    assert first_job["status"] == "done", first_job
    first_measurement = first_job["measurement"]
    assert db.get_user_by_id(user["id"])["sex"] == "male"

    db.set_user_sex(user["id"], "female")
    with open(os.environ["WYB_SAMPLE_PDF"], "rb") as handle:
        conflict = client.post(
            "/api/measurements/upload",
            files={"file": ("inbody.pdf", handle, "application/pdf")},
        )
    assert conflict.status_code == 202
    conflict_job = conflict.json()
    assert conflict_job["status"] == "confirmation"
    assert conflict_job["error_code"] == "sex_mismatch"
    assert conflict_job["measurement_id"] is None
    detail = conflict_job["error_details"]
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
    assert confirmed.status_code == 202
    assert confirmed.json()["status"] == "done"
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
    assert response.status_code == 202
    job = response.json()
    assert job["status"] == "done", job
    data = job["measurement"]
    assert data["weight_kg"] == 75.7
    assert data["segments"]["muscle"]["torso"]["kg"] == 26.18

    listed = client.get("/api/measurements").json()
    assert len(listed) == 1

    other = TestClient(app)
    register_and_login(other, "other@example.com", "Other")
    assert client.get(f"/api/pdf-jobs/{job['id']}").status_code == 200
    assert other.get(f"/api/pdf-jobs/{job['id']}").status_code == 404

    assert client.delete(f"/api/measurements/{data['id']}").status_code == 204
    assert client.get("/api/measurements").json() == []
