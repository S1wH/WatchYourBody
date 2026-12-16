from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app import db
from app.services import notifications, reminders


def test_max_and_telegram_payloads(monkeypatch) -> None:
    captured: dict = {}

    def fake_post(url, payload, headers=None, timeout=12):
        captured.update(url=url, payload=payload, headers=headers)
        return True

    monkeypatch.setattr(notifications, "_post", fake_post)
    monkeypatch.setattr(notifications, "MAX_BOT_TOKEN", "max-token")
    monkeypatch.setattr(notifications, "TELEGRAM_BOT_TOKEN", "tg-token")

    assert notifications.send_notification("max", "42", "привет")
    assert captured["url"].startswith("https://platform-api2.max.ru/messages?")
    assert "user_id=42" in captured["url"]
    assert captured["headers"]["Authorization"] == "max-token"
    assert captured["payload"] == {"text": "привет"}

    assert notifications.send_notification("max", "chat:99", "в чат")
    assert "chat_id=99" in captured["url"]

    assert notifications.send_notification("telegram", "-1001", "телеграм")
    assert captured["url"].endswith("/bottg-token/sendMessage")
    assert captured["payload"]["chat_id"] == "-1001"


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
        provider="max",
        chat_id="123",
        new_report=True,
        inactivity=True,
        goals=True,
        training=True,
        training_time="09:00",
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
        "send_notification",
        lambda provider, chat_id, text: sent.append(text) or True,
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
