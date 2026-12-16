from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path

from app.services.backup import create_db_backup


def _make_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, value TEXT)")
    connection.execute("INSERT INTO notes (value) VALUES ('hello')")
    connection.commit()
    connection.close()


def test_backup_is_consistent_and_rotated(tmp_path: Path) -> None:
    db_path = tmp_path / "source.db"
    _make_db(db_path)
    backup_dir = tmp_path / "backups"

    first = create_db_backup(db_path, backup_dir, keep=2)
    assert first.suffix == ".gz"
    assert first.with_name(first.name + ".json").is_file()

    restored = tmp_path / "restored.db"
    with gzip.open(first, "rb") as packed:
        restored.write_bytes(packed.read())
    connection = sqlite3.connect(restored)
    assert connection.execute("SELECT value FROM notes").fetchone()[0] == "hello"
    connection.close()

    manifest = json.loads(first.with_name(first.name + ".json").read_text("utf-8"))
    assert manifest["file"] == first.name
    assert len(manifest["sha256"]) == 64

    create_db_backup(db_path, backup_dir, keep=2)
    create_db_backup(db_path, backup_dir, keep=2)
    assert len(list(backup_dir.glob("*.db.gz"))) == 2
    assert len(list(backup_dir.glob("*.json"))) == 2


def test_backup_rejects_missing_db(tmp_path: Path) -> None:
    try:
        create_db_backup(tmp_path / "missing.db", tmp_path / "backups")
    except FileNotFoundError:
        pass
    else:  # pragma: no cover - explicit failure message
        raise AssertionError("expected FileNotFoundError")
