from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from app import db
from app.services import notifications, reminders, web_push


def test_web_push_payload(monkeypatch) -> None:
    captured: dict = {}

    def fake_webpush(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(web_push, "webpush", fake_webpush)
    monkeypatch.setattr(web_push, "push_available", lambda: True)
    monkeypatch.setattr(db, "touch_push_subscription", lambda endpoint: None)

    subscription = {
        "endpoint": "https://fcm.googleapis.com/wp/abc",
        "p256dh": "public-key",
        "auth": "auth-secret",
    }
    assert web_push.send_to_subscription(subscription, "Заголовок", "Текст", "/chats")
    assert captured["subscription_info"]["endpoint"] == subscription["endpoint"]
    assert captured["subscription_info"]["keys"]["p256dh"] == "public-key"
    assert json.loads(captured["data"]) == {
        "title": "Заголовок",
        "body": "Текст",
        "url": "/chats",
    }


def test_push_endpoint_validation() -> None:
    web_push.validate_endpoint("https://fcm.googleapis.com/wp/abc")
    web_push.validate_endpoint("https://web.push.apple.com/1")
    with pytest.raises(web_push.PushEndpointError):
        web_push.validate_endpoint("http://fcm.googleapis.com/wp/abc")
    with pytest.raises(web_push.PushEndpointError):
        web_push.validate_endpoint("https://127.0.0.1/internal")


def _user_with_settings(tmp_path: Path, monkeypatch) -> dict:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "notify.db")
    db.init_db()
    user = db.create_user(
        email="notify@example.com",
        password_hash="x",
        display_name="Notify",
    )
    db.set_notification_settings(
        user["id"],
        new_report=True,
        inactivity=True,
        goals=True,
        training=True,
        training_time="09:00",
    )
    db.upsert_push_subscription(
        user["id"],
        "https://fcm.googleapis.com/test-sub",
        "key",
        "auth",
        None,
    )
    return user


def test_reminders_dedupe_and_training(tmp_path: Path, monkeypatch) -> None:
    user = _user_with_settings(tmp_path, monkeypatch)
    db.set_user_goals(user["id"], 70, 18, 35)
    db.upsert_measurement(
        user["id"],
        {
            "measured_at": "2026-12-08",
            "weight_kg": 75,
            "muscle_mass_kg": 33,
            "body_fat_pct": 25,
        },
    )
    sent: list[str] = []
    monkeypatch.setattr(
        notifications,
        "send_to_user",
        lambda user_id, title, text, url="/": sent.append(text) or 1,
    )

    # Wednesday 13:00 MSK, no training day configured yet.
    now = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
    assert reminders.run_due_reminders(now) == 1
    assert "недели" in sent[0]
    assert reminders.run_due_reminders(now) == 0  # same week

    # Two weeks without a report and goals set -> goal reminder.
    old = db.list_measurements(user["id"], limit=1)[0]
    db.delete_measurement(user["id"], old["id"])
    db.upsert_measurement(
        user["id"],
        {
            "measured_at": "2026-12-01",
            "weight_kg": 76,
            "muscle_mass_kg": 33,
            "body_fat_pct": 25,
        },
    )
    assert reminders.run_due_reminders(now) == 1
    assert "целях" in sent[-1]

    # Training day: reminder at 09:00 local (06:00 UTC).
    db.set_training_days(user["id"], [2])  # Wednesday
    morning = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)
    assert reminders.run_due_reminders(morning) == 1
    assert "тренировка" in sent[-1]
    assert reminders.run_due_reminders(morning) == 0  # once per day
