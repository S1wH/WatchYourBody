"""DeepSeek-powered progress analysis, cached by measurement hash."""

from __future__ import annotations

import hashlib
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from .. import db
from ..core.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    DEEPSEEK_TIMEOUT,
)

logger = logging.getLogger(__name__)
KIND = "progress"


def _payload(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "date": row.get("measured_at"),
            "weight_kg": row.get("weight_kg"),
            "muscle_kg": row.get("muscle_mass_kg"),
            "fat_pct": row.get("body_fat_pct"),
            "visceral_fat": row.get("visceral_fat"),
            "bmi": row.get("bmi"),
            "score": row.get("inbody_score"),
        }
        for row in rows[:12]
    ]


def _input_hash(user: dict, rows: list[dict[str, Any]]) -> str:
    payload = {
        "measurements": _payload(rows),
        "goals": [
            user.get("goal_weight_kg"),
            user.get("goal_body_fat_pct"),
            user.get("goal_muscle_mass_kg"),
        ],
        "sex": user.get("sex"),
        "birth_date": user.get("birth_date"),
    }
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def _prompt(user: dict, rows: list[dict[str, Any]]) -> str:
    goals = []
    if user.get("goal_weight_kg") is not None:
        goals.append(f"вес {user['goal_weight_kg']} кг")
    if user.get("goal_body_fat_pct") is not None:
        goals.append(f"жир {user['goal_body_fat_pct']} %")
    if user.get("goal_muscle_mass_kg") is not None:
        goals.append(f"мышцы {user['goal_muscle_mass_kg']} кг")
    return (
        "Ты фитнес-аналитик. Проанализируй измерения InBody пользователя. "
        "Не ставь диагнозы и не обещай медицинский эффект. Ответь кратко по-русски.\n"
        'Верни строго JSON: {"summary": "2-3 предложения", '
        '"highlights": ["до 4 коротких фактов"], '
        '"next_steps": ["до 3 практичных шагов"]}.\n'
        f"Цели: {', '.join(goals) or 'не заданы'}.\n"
        f"Данные (от старых к новым): {json.dumps(_payload(rows)[::-1], ensure_ascii=False)}"
    )


def _call_deepseek(prompt: str) -> str:
    request = urllib.request.Request(
        f"{DEEPSEEK_BASE_URL.rstrip('/')}/chat/completions",
        data=json.dumps(
            {
                "model": DEEPSEEK_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": "Ты краткий и аккуратный фитнес-аналитик.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
            },
            ensure_ascii=False,
        ).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=DEEPSEEK_TIMEOUT) as response:
        data = json.load(response)
    return data["choices"][0]["message"]["content"]


def _parse(content: str) -> dict[str, Any]:
    data = json.loads(content)
    highlights = [
        str(item).strip()[:220]
        for item in data.get("highlights", [])
        if str(item).strip()
    ][:4]
    next_steps = [
        str(item).strip()[:220]
        for item in data.get("next_steps", [])
        if str(item).strip()
    ][:3]
    return {
        "summary": str(data.get("summary", "")).strip()[:900],
        "highlights": highlights,
        "next_steps": next_steps,
    }


def _response(
    *,
    available: bool,
    cached: bool,
    parsed: dict[str, Any] | None = None,
    generated_at: str | None = None,
    error: str | None = None,
    stale: bool = False,
) -> dict[str, Any]:
    return {
        "available": available,
        "cached": cached,
        "stale": stale,
        "summary": (parsed or {}).get("summary"),
        "highlights": (parsed or {}).get("highlights", []),
        "next_steps": (parsed or {}).get("next_steps", []),
        "generated_at": generated_at,
        "error": error,
    }


def generate_progress_insight(
    user: dict, rows: list[dict[str, Any]], force: bool = False
) -> dict[str, Any]:
    if not rows:
        return _response(
            available=True,
            cached=False,
            parsed={"summary": "Добавьте первое измерение — и здесь появится разбор прогресса.", "highlights": [], "next_steps": []},
        )

    digest = _input_hash(user, rows)
    cached = db.get_ai_insight(user["id"], KIND)
    if cached and cached["input_hash"] == digest and not force:
        return _response(
            available=True,
            cached=True,
            parsed=json.loads(cached["content"]),
            generated_at=cached["generated_at"],
        )

    if not DEEPSEEK_API_KEY:
        if cached:
            return _response(
                available=False,
                cached=True,
                parsed=json.loads(cached["content"]),
                generated_at=cached["generated_at"],
                stale=True,
            )
        return _response(available=False, cached=False)

    try:
        parsed = _parse(_call_deepseek(_prompt(user, rows)))
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("DeepSeek insight failed: %s", exc)
        if cached:
            return _response(
                available=True,
                cached=True,
                parsed=json.loads(cached["content"]),
                generated_at=cached["generated_at"],
                error="AI временно недоступен, показан прошлый разбор.",
                stale=True,
            )
        return _response(
            available=True,
            cached=False,
            error="AI временно недоступен. Попробуйте позже.",
        )

    saved = db.save_ai_insight(
        user["id"], KIND, digest, json.dumps(parsed, ensure_ascii=False)
    )
    return _response(
        available=True,
        cached=False,
        parsed=parsed,
        generated_at=saved["generated_at"],
    )
