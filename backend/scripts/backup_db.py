#!/usr/bin/env python3
"""Create a compressed, rotated SQLite backup.

Examples
--------
    python scripts/backup_db.py
    python scripts/backup_db.py --keep 14
    python scripts/backup_db.py --dir /mnt/external/wyb-backups
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import BACKUP_DIR, BACKUP_KEEP, DB_PATH  # noqa: E402
from app.services.backup import create_db_backup  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Compressed SQLite backup")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--dir", type=Path, default=BACKUP_DIR)
    parser.add_argument("--keep", type=int, default=BACKUP_KEEP)
    args = parser.parse_args()

    path = create_db_backup(args.db, args.dir, keep=args.keep)
    size_mb = path.stat().st_size / (1024 * 1024)
    print(f"Бэкап создан: {path} ({size_mb:.2f} МБ)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
