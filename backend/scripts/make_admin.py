"""Grant administrator rights to an existing account."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _guard import GuardError, require_confirmation  # noqa: E402
from app import db  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Make a WatchYourBody user an admin")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    email = args.email.strip().lower()
    try:
        require_confirmation(
            f"выдача прав администратора {email}",
            "СДЕЛАТЬ АДМИНОМ",
        )
    except GuardError as exc:
        print(f"Защита: {exc}")
        return 2

    db.init_db()
    user = db.get_user_by_email(email)
    if user is None:
        print("Пользователь не найден")
        return 1
    db.set_admin(user["id"], True)
    print(f"Пользователь {user['email']} теперь администратор")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
