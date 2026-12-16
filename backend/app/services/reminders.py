"""Background reminders: inactivity, goals and the training schedule."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import db
from ..core.config import (
    NOTIFICATIONS_ENABLED,
    TIMEZONE,
    TRAINING_REMINDER_MINUTES,
)
from .notifications import notify_user

logger = logging.getLogger(__name__)

_task: asyncio.Task | None = None


def _last_activity_day(user: dict) -> date:
    rows = db.list_measurements(user["id"], limit=1)
    raw = rows[0]["measured_at"] if rows else user["created_at"]
    return date.fromisoformat(str(raw)[:10])


def _goals_text(user: dict) -> str:
    parts: list[str] = []
    if user.get("goal_weight_kg") is not None:
        parts.append(f"вес {user['goal_weight_kg']:g} кг")
    if user.get("goal_body_fat_pct") is not None:
        parts.append(f"жир {user['goal_body_fat_pct']:g} %")
    if user.get("goal_muscle_mass_kg") is not None:
        parts.append(f"мышцы {user['goal_muscle_mass_kg']:g} кг")
    return ", ".join(parts)


def run_due_reminders(now: datetime | None = None) -> int:
    """Send all reminders that are due. Returns how many were sent."""
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(TIMEZONE))
    today = local.date()
    iso = today.isocalendar()
    sent = 0

    for user in db.list_notification_recipients():
        days = (today - _last_activity_day(user)).days
        has_goals = any(
            user.get(key) is not None
            for key in (
                "goal_weight_kg",
                "goal_body_fat_pct",
                "goal_muscle_mass_kg",
            )
        )

        if days >= 14 and has_goals and user.get("notify_goals"):
            text = (
                "Больше двух недель без новых отчётов. "
                f"Помни о целях: {_goals_text(user)}."
            )
            if notify_user(
                user["id"], "goals", text, f"{iso.year}-W{iso.week // 2}"
            ):
                sent += 1
        elif days >= 7 and user.get("notify_inactivity"):
            if notify_user(
                user["id"],
                "inactivity",
                "Давно не было новых отчётов (больше недели) — пора на тренировку 💪",
                f"{iso.year}-W{iso.week}",
            ):
                sent += 1

        schedule = db.training_schedule(user["id"])
        if not schedule:
            fallback = user.get("training_time") or "09:00"
            schedule = {
                day: fallback for day in db.training_days(user["id"])
            }
        training_time = schedule.get(local.weekday())
        if user.get("notify_training") and training_time:
            try:
                hours, minutes = (int(part) for part in training_time.split(":"))
                training_at = local.replace(
                    hour=hours, minute=minutes, second=0, microsecond=0
                )
            except (ValueError, TypeError):
                training_at = None
            if (
                training_at is not None
                and training_at - timedelta(minutes=TRAINING_REMINDER_MINUTES)
                <= local
                <= training_at + timedelta(hours=2)
            ):
                if notify_user(
                    user["id"],
                    "training",
                    f"Сегодня тренировка в {training_time}. "
                    f"Напоминание за {TRAINING_REMINDER_MINUTES} минут 🏋️",
                    f"{today.isoformat()}-{training_time}",
                ):
                    sent += 1

    return sent


async def _loop() -> None:
    while True:
        try:
            await asyncio.to_thread(run_due_reminders)
        except Exception:  # noqa: BLE001 - reminders must not kill the app
            logger.exception("Reminder pass failed")
        await asyncio.sleep(60)


def start_reminders() -> None:
    global _task
    if not NOTIFICATIONS_ENABLED or _task is not None:
        return
    _task = asyncio.create_task(_loop())


async def stop_reminders() -> None:
    global _task
    task = _task
    _task = None
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
