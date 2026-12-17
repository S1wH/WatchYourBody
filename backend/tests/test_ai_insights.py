from __future__ import annotations

import json
from pathlib import Path

from app import db
from app.services import ai_insights


def _user_with_measurement(tmp_path: Path, monkeypatch) -> dict:
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ai.db")
    db.init_db()
    user = db.create_user(
        email="ai@example.com",
        password_hash="x",
        display_name="AI User",
    )
    db.upsert_measurement(
        user["id"],
        {
            "measured_at": "2026-12-08",
            "weight_kg": 75,
            "muscle_mass_kg": 34,
            "body_fat_pct": 20,
        },
    )
    return user


def test_generate_and_cache(tmp_path: Path, monkeypatch) -> None:
    user = _user_with_measurement(tmp_path, monkeypatch)
    rows = db.list_measurements(user["id"])
    calls: list[str] = []

    def fake_call(prompt: str) -> str:
        calls.append(prompt)
        return json.dumps(
            {
                "summary": "Прогресс идёт.",
                "highlights": ["Мышцы растут"],
                "next_steps": ["Продолжать план"],
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(ai_insights, "DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr(ai_insights, "_call_deepseek", fake_call)

    first = ai_insights.generate_progress_insight(user, rows)
    assert first["summary"] == "Прогресс идёт."
    assert first["cached"] is False
    assert len(calls) == 1

    second = ai_insights.generate_progress_insight(user, rows)
    assert second["cached"] is True
    assert len(calls) == 1

    third = ai_insights.generate_progress_insight(user, rows, force=True)
    assert third["cached"] is False
    assert len(calls) == 2


def test_without_api_key(tmp_path: Path, monkeypatch) -> None:
    user = _user_with_measurement(tmp_path, monkeypatch)
    rows = db.list_measurements(user["id"])
    monkeypatch.setattr(ai_insights, "DEEPSEEK_API_KEY", "")
    result = ai_insights.generate_progress_insight(user, rows)
    assert result["available"] is False
    assert result["summary"] is None
