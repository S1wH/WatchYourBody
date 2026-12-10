"""SQLite data layer: users, sessions, friendships and measurements."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    email                   TEXT COLLATE NOCASE UNIQUE,
    password_hash           TEXT,
    display_name            TEXT NOT NULL,
    avatar_url              TEXT,
    sex                     TEXT,
    friend_code             TEXT NOT NULL UNIQUE,
    email_verified          INTEGER NOT NULL DEFAULT 0,
    verification_token_hash TEXT,
    verification_expires_at INTEGER,
    verification_sent_at    INTEGER,
    created_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);

CREATE TABLE IF NOT EXISTS friendships (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    addressee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_low     INTEGER NOT NULL,
    user_high    INTEGER NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted')),
    created_at   TEXT NOT NULL,
    responded_at TEXT,
    CHECK (requester_id <> addressee_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_friendships_pair
    ON friendships (user_low, user_high);

CREATE TABLE IF NOT EXISTS measurements (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    measured_at         TEXT NOT NULL,
    weight_kg           REAL NOT NULL,
    muscle_mass_kg      REAL NOT NULL,
    body_fat_pct        REAL NOT NULL,
    body_fat_kg         REAL,
    water_kg            REAL,
    protein_kg          REAL,
    bone_kg             REAL,
    visceral_fat        REAL,
    bmi                 REAL,
    lean_mass_kg        REAL,
    bmr_kcal            REAL,
    daily_calories_kcal REAL,
    ideal_weight_kg     REAL,
    inbody_score        INTEGER,
    height_cm           REAL,
    age                 INTEGER,
    segments_json       TEXT,
    source_filename     TEXT,
    created_at          TEXT NOT NULL
);
"""

FIELDS = (
    "measured_at",
    "weight_kg",
    "muscle_mass_kg",
    "body_fat_pct",
    "body_fat_kg",
    "water_kg",
    "protein_kg",
    "bone_kg",
    "visceral_fat",
    "bmi",
    "lean_mass_kg",
    "bmr_kcal",
    "daily_calories_kcal",
    "ideal_weight_kg",
    "inbody_score",
    "height_cm",
    "age",
    "segments_json",
    "source_filename",
)

MAIN_FIELDS = (
    "measured_at",
    "weight_kg",
    "muscle_mass_kg",
    "body_fat_pct",
    "visceral_fat",
    "bmi",
    "inbody_score",
)

_FRIEND_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    """Upgrade older databases in place."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(measurements)")}
    if "user_id" not in columns:
        conn.execute("ALTER TABLE measurements ADD COLUMN user_id INTEGER")
    # The old index was global; measurements are now unique per user and date.
    conn.execute("DROP INDEX IF EXISTS idx_measurements_measured_at")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_measurements_user_date "
        "ON measurements (user_id, measured_at)"
    )

    user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "email_verified" not in user_columns:
        # Accounts that existed before e-mail verification stay usable.
        conn.execute(
            "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1"
        )
    if "verification_token_hash" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN verification_token_hash TEXT")
    if "verification_expires_at" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN verification_expires_at INTEGER")
    if "verification_sent_at" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN verification_sent_at INTEGER")
    if "sex" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN sex TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_users_verification ON users (verification_token_hash)"
    )


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        try:
            os.chmod(DB_PATH.parent, 0o700)
        except OSError:
            pass
    with connect() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
    if os.name == "posix":
        for path in (
            DB_PATH,
            DB_PATH.with_name(DB_PATH.name + "-wal"),
            DB_PATH.with_name(DB_PATH.name + "-shm"),
        ):
            if path.exists():
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


def _new_friend_code(conn: sqlite3.Connection) -> str:
    while True:
        code = "".join(secrets.choice(_FRIEND_CODE_ALPHABET) for _ in range(6))
        exists = conn.execute("SELECT 1 FROM users WHERE friend_code = ?", (code,)).fetchone()
        if not exists:
            return code


def create_user(
    *,
    email: str | None,
    password_hash: str | None,
    display_name: str,
    avatar_url: str | None = None,
    sex: str | None = None,
) -> dict[str, Any]:
    with connect() as conn:
        if email and conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise ValueError("email_taken")
        code = _new_friend_code(conn)
        try:
            cursor = conn.execute(
                """
                INSERT INTO users
                    (email, password_hash, display_name, avatar_url, sex, friend_code, email_verified, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (email, password_hash, display_name, avatar_url, sex, code, _now()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("email_taken") from exc
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
    assert row is not None
    return dict(row)


def save_verification_token(user_id: int, token_hash: str, expires_at: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET verification_token_hash = ?,
                   verification_expires_at = ?,
                   verification_sent_at = ?
             WHERE id = ?
            """,
            (token_hash, expires_at, int(time.time()), user_id),
        )


def find_user_by_verification(token_hash: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM users
             WHERE verification_token_hash = ? AND verification_expires_at > ?
            """,
            (token_hash, int(time.time())),
        ).fetchone()
    return dict(row) if row else None


def mark_email_verified(user_id: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET email_verified = 1,
                   verification_token_hash = NULL,
                   verification_expires_at = NULL
             WHERE id = ?
            """,
            (user_id,),
        )


def delete_user(user_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def set_user_sex(user_id: int, sex: str) -> dict[str, Any]:
    with connect() as conn:
        conn.execute("UPDATE users SET sex = ? WHERE id = ?", (sex, user_id))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_user_email(user_id: int, email: str) -> dict[str, Any]:
    with connect() as conn:
        try:
            conn.execute(
                "UPDATE users SET email = ?, email_verified = 0 WHERE id = ?",
                (email, user_id),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("email_taken") from exc
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_user_avatar(user_id: int, avatar_url: str | None) -> dict[str, Any]:
    with connect() as conn:
        conn.execute("UPDATE users SET avatar_url = ? WHERE id = ?", (avatar_url, user_id))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def find_user_for_friend(query: str) -> dict[str, Any] | None:
    query = query.strip()
    if not query:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ? OR friend_code = ?",
            (query.lower(), query.upper()),
        ).fetchone()
    return dict(row) if row else None


def claim_orphan_measurements(user_id: int) -> None:
    """Attach measurements from a pre-auth database to the first account."""
    with connect() as conn:
        conn.execute("UPDATE measurements SET user_id = ? WHERE user_id IS NULL", (user_id,))


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def create_session(token_hash: str, user_id: int, expires_at: int) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, expires_at, _now()),
        )


def get_user_by_session(token_hash: str) -> dict[str, Any] | None:
    now = int(time.time())
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        row = conn.execute(
            """
            SELECT u.*
              FROM sessions s
              JOIN users u ON u.id = s.user_id
             WHERE s.token_hash = ? AND s.expires_at > ?
            """,
            (token_hash, now),
        ).fetchone()
    return dict(row) if row else None


def delete_session(token_hash: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


# ---------------------------------------------------------------------------
# Measurements
# ---------------------------------------------------------------------------


def _row_to_measurement(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw_segments = data.pop("segments_json", None)
    data["segments"] = json.loads(raw_segments) if raw_segments else None
    return data


def upsert_measurement(user_id: int, values: dict[str, Any]) -> dict[str, Any]:
    """Insert a measurement or replace the one for the same user and date."""
    payload: dict[str, Any] = {"user_id": user_id}
    payload.update({field: values.get(field) for field in FIELDS})
    payload["created_at"] = _now()
    if isinstance(payload["segments_json"], (dict, list)):
        payload["segments_json"] = json.dumps(payload["segments_json"], ensure_ascii=False)

    columns = ", ".join(payload)
    placeholders = ", ".join(f":{name}" for name in payload)
    updates = ", ".join(
        f"{name} = excluded.{name}" for name in payload if name != "measured_at"
    )
    sql = (
        f"INSERT INTO measurements ({columns}) VALUES ({placeholders}) "
        f"ON CONFLICT(user_id, measured_at) DO UPDATE SET {updates}"
    )
    with connect() as conn:
        conn.execute(sql, payload)
        row = conn.execute(
            "SELECT * FROM measurements WHERE user_id = ? AND measured_at = ?",
            (user_id, payload["measured_at"]),
        ).fetchone()
    assert row is not None
    return _row_to_measurement(row)


def list_measurements(user_id: int, limit: int = 500) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM measurements
             WHERE user_id = ?
             ORDER BY measured_at DESC, id DESC
             LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [_row_to_measurement(row) for row in rows]


def get_measurement(user_id: int, measurement_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM measurements WHERE id = ? AND user_id = ?",
            (measurement_id, user_id),
        ).fetchone()
    return _row_to_measurement(row) if row else None


def delete_measurement(user_id: int, measurement_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM measurements WHERE id = ? AND user_id = ?",
            (measurement_id, user_id),
        )
    return cursor.rowcount > 0


def main_measurements(user_id: int, limit: int = 100) -> list[dict[str, Any]]:
    """Only the metrics a friend is allowed to see."""
    columns = ", ".join(MAIN_FIELDS)
    with connect() as conn:
        rows = conn.execute(
            f"""
            SELECT {columns}
              FROM measurements
             WHERE user_id = ?
             ORDER BY measured_at DESC, id DESC
             LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Friendships
# ---------------------------------------------------------------------------


def send_friend_request(requester_id: int, query: str) -> dict[str, Any]:
    target = find_user_for_friend(query)
    if target is None:
        raise LookupError("user_not_found")
    if target["id"] == requester_id:
        raise ValueError("self_request")

    low, high = sorted((requester_id, target["id"]))
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM friendships WHERE user_low = ? AND user_high = ?", (low, high)
        ).fetchone()
        if row is not None:
            if row["status"] == "accepted":
                raise ValueError("already_friends")
            if row["requester_id"] == requester_id:
                raise ValueError("already_sent")
            conn.execute(
                "UPDATE friendships SET status = 'accepted', responded_at = ? WHERE id = ?",
                (_now(), row["id"]),
            )
            return {"status": "accepted", "friendship_id": row["id"], "user": target}

        cursor = conn.execute(
            """
            INSERT INTO friendships
                (requester_id, addressee_id, user_low, user_high, status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (requester_id, target["id"], low, high, _now()),
        )
        return {
            "status": "pending",
            "friendship_id": cursor.lastrowid,
            "user": target,
        }


def list_friends(user_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT u.*
              FROM friendships f
              JOIN users u
                ON u.id = CASE WHEN f.requester_id = ? THEN f.addressee_id ELSE f.requester_id END
             WHERE f.status = 'accepted'
               AND (f.requester_id = ? OR f.addressee_id = ?)
             ORDER BY u.display_name COLLATE NOCASE
            """,
            (user_id, user_id, user_id),
        ).fetchall()
    return [dict(row) for row in rows]


def list_friend_requests(user_id: int) -> dict[str, list[dict[str, Any]]]:
    with connect() as conn:
        incoming = conn.execute(
            """
            SELECT f.id AS request_id, f.created_at,
                   u.id AS user_id, u.display_name, u.avatar_url
              FROM friendships f
              JOIN users u ON u.id = f.requester_id
             WHERE f.addressee_id = ? AND f.status = 'pending'
             ORDER BY f.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        outgoing = conn.execute(
            """
            SELECT f.id AS request_id, f.created_at,
                   u.id AS user_id, u.display_name, u.avatar_url
              FROM friendships f
              JOIN users u ON u.id = f.addressee_id
             WHERE f.requester_id = ? AND f.status = 'pending'
             ORDER BY f.created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return {
        "incoming": [dict(row) for row in incoming],
        "outgoing": [dict(row) for row in outgoing],
    }


def accept_friend_request(request_id: int, user_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            """
            UPDATE friendships
               SET status = 'accepted', responded_at = ?
             WHERE id = ? AND addressee_id = ? AND status = 'pending'
            """,
            (_now(), request_id, user_id),
        )
    return cursor.rowcount > 0


def decline_friend_request(request_id: int, user_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM friendships WHERE id = ? AND addressee_id = ? AND status = 'pending'",
            (request_id, user_id),
        )
    return cursor.rowcount > 0


def remove_friend(user_id: int, friend_id: int) -> bool:
    low, high = sorted((user_id, friend_id))
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM friendships WHERE user_low = ? AND user_high = ? AND status = 'accepted'",
            (low, high),
        )
    return cursor.rowcount > 0


def are_friends(user_id: int, other_id: int) -> bool:
    low, high = sorted((user_id, other_id))
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM friendships WHERE user_low = ? AND user_high = ? AND status = 'accepted'",
            (low, high),
        ).fetchone()
    return row is not None
