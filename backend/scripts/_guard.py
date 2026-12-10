"""Shared protection for operator-only CLI scripts.

This is a safety net against accidental runs, not a replacement for OS
permissions: anyone with shell access to the server can bypass Python code.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


class GuardError(RuntimeError):
    pass


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def check_permissions() -> None:
    if os.name != "posix":
        return
    env_path = _project_root() / ".env"
    if env_path.exists():
        mode = env_path.stat().st_mode & 0o777
        if mode & 0o077:
            raise GuardError(
                f".env доступен группе/другим ({oct(mode)}). "
                f"Выполните: chmod 600 {env_path}"
            )
    scripts_dir = Path(__file__).resolve().parent
    mode = scripts_dir.stat().st_mode & 0o777
    if mode & 0o022:
        raise GuardError(
            f"Каталог scripts доступен на запись другим ({oct(mode)}). "
            f"Выполните: chmod 700 {scripts_dir}"
        )


def require_confirmation(action: str, phrase: str) -> None:
    """Ask the operator to type an exact phrase before a dangerous action."""
    check_permissions()
    if not sys.stdin.isatty():
        raise GuardError(
            "Нет интерактивного терминала. Такие действия запускаются только "
            "вручную с сервера (SSH), а не из веб-процесса или cron."
        )
    print(f"\nДействие: {action}")
    try:
        answer = input(f"Введите «{phrase}», чтобы продолжить: ").strip()
    except (EOFError, KeyboardInterrupt) as exc:
        raise GuardError("Ввод отменён или недоступен") from exc
    if answer != phrase:
        raise GuardError("Отменено: фраза не совпала")


def run_guarded(action: str, phrase: str, callback) -> int:
    try:
        require_confirmation(action, phrase)
        return callback()
    except GuardError as exc:
        print(f"Защита: {exc}")
        return 2
