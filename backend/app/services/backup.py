"""Space-aware compressed SQLite backups.

The database is copied with sqlite3's online backup API, so the snapshot is
consistent even while the app is running in WAL mode. The copy is verified,
gzipped and described by a small JSON manifest next to it.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MIN_FREE_BYTES = 200 * 1024 * 1024
CHUNK = 1024 * 1024


def _free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def _backup_files(backup_dir: Path) -> list[Path]:
    return sorted(backup_dir.glob("watchyourbody-*.db.gz"))


def _prune(backup_dir: Path, keep: int) -> list[Path]:
    files = _backup_files(backup_dir)
    removed: list[Path] = []
    for old in files[: max(0, len(files) - keep)]:
        old.unlink(missing_ok=True)
        old.with_name(old.name + ".json").unlink(missing_ok=True)
        removed.append(old)
    return removed


def _ensure_space(backup_dir: Path, needed: int, keep: int) -> None:
    if _free_bytes(backup_dir) >= needed:
        return
    # Make room by dropping the oldest backups first.
    for keep_count in range(max(1, keep - 1), 0, -1):
        _prune(backup_dir, keep_count)
        if _free_bytes(backup_dir) >= needed:
            return
    raise RuntimeError(
        f"Недостаточно места для бэкапа: нужно {needed // (1024 * 1024)} МБ, "
        f"свободно {_free_bytes(backup_dir) // (1024 * 1024)} МБ"
    )


def create_db_backup(
    db_path: Path | str,
    backup_dir: Path | str,
    keep: int = 7,
    min_free_bytes: int = MIN_FREE_BYTES,
) -> Path:
    """Create one compressed backup and keep at most ``keep`` of them."""
    db_path = Path(db_path)
    backup_dir = Path(backup_dir)
    keep = max(1, keep)

    if not db_path.is_file():
        raise FileNotFoundError(f"База не найдена: {db_path}")

    backup_dir.mkdir(parents=True, exist_ok=True)
    db_size = db_path.stat().st_size
    # A gzip copy is normally smaller than the source, but leave headroom.
    _ensure_space(backup_dir, max(min_free_bytes, db_size * 2), keep)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    tmp_path = backup_dir / f".watchyourbody-{stamp}.db.tmp"
    gz_path = backup_dir / f"watchyourbody-{stamp}.db.gz"

    source = sqlite3.connect(db_path)
    target = sqlite3.connect(tmp_path)
    try:
        source.backup(target)
        integrity = target.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise RuntimeError(f"Проверка целостности не пройдена: {integrity}")
    finally:
        target.close()
        source.close()

    digest = hashlib.sha256()
    try:
        with tmp_path.open("rb") as raw, gzip.open(
            gz_path, "wb", compresslevel=9
        ) as packed:
            while chunk := raw.read(CHUNK):
                digest.update(chunk)
                packed.write(chunk)
    except Exception:
        gz_path.unlink(missing_ok=True)
        raise
    finally:
        tmp_path.unlink(missing_ok=True)

    manifest = {
        "file": gz_path.name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": str(db_path),
        "source_bytes": db_size,
        "backup_bytes": gz_path.stat().st_size,
        "sha256": digest.hexdigest(),
    }
    gz_path.with_name(gz_path.name + ".json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _prune(backup_dir, keep)
    return gz_path
