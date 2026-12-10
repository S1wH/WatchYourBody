"""Print the login journal (developer/admin CLI)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _guard import GuardError, check_permissions  # noqa: E402
from app import db  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Show WatchYourBody login events")
    parser.add_argument("--user-id", type=int, default=None)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()

    try:
        check_permissions()
    except GuardError as exc:
        print(f"Защита: {exc}")
        return 2

    db.init_db()
    events = db.list_login_events(
        user_id=args.user_id,
        limit=max(1, min(args.limit, 500)),
    )
    if not events:
        print("Записей нет")
        return 0

    for event in events:
        who = event.get("email") or event.get("display_name") or "unknown"
        status = "OK" if event["success"] else "FAIL"
        reason = event.get("reason") or ""
        print(
            f"{event['created_at']}  {status:4}  {who:30}  "
            f"{event.get('ip') or '-':15}  {event['method']:14}  {reason}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
