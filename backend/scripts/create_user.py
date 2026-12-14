"""Create an already-verified account from the command line.

Useful when SMTP is not available yet (for example on a free host with blocked
outbound mail) or for creating the first account on a fresh server.

Run from the backend directory:
    python scripts/create_user.py --email me@example.com --name "Павел"
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _guard import GuardError, check_permissions, require_confirmation  # noqa: E402
from app import db  # noqa: E402
from app.core.auth import hash_password, normalize_email, valid_email  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a verified WatchYourBody account")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="")
    parser.add_argument("--password", default="", help="Prompted securely when omitted")
    parser.add_argument(
        "--admin",
        action="store_true",
        help="Grant administrator rights",
    )
    args = parser.parse_args()

    email = normalize_email(args.email)
    if not valid_email(email):
        print("Некорректный адрес почты")
        return 1

    try:
        check_permissions()
        if args.admin:
            require_confirmation(
                f"создание администратора {email}",
                "СОЗДАТЬ АДМИНА",
            )
    except GuardError as exc:
        print(f"Защита: {exc}")
        return 2

    password = args.password or getpass.getpass("Пароль (минимум 8 символов): ")
    if len(password) < 8:
        print("Пароль должен быть не короче 8 символов")
        return 1

    db.init_db()
    try:
        user = db.create_user(
            email=email,
            password_hash=hash_password(password),
            display_name=(args.name or email.split("@")[0])[:80],
        )
    except ValueError:
        print("Пользователь с такой почтой уже существует")
        return 1

    db.mark_email_verified(user["id"])
    db.claim_orphan_measurements(user["id"])
    if args.admin:
        db.set_admin(user["id"], True)
    suffix = " · администратор" if args.admin else ""
    print(f"Готово: {email} · код для друзей: {user['friend_code']}{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
