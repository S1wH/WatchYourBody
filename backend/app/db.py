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

from .core.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    email                   TEXT COLLATE NOCASE UNIQUE,
    password_hash           TEXT,
    display_name            TEXT NOT NULL,
    avatar_url              TEXT,
    sex                     TEXT,
    birth_date              TEXT,
    partner_id              INTEGER REFERENCES users(id) ON DELETE SET NULL,
    goal_weight_kg          REAL,
    goal_body_fat_pct       REAL,
    goal_muscle_mass_kg     REAL,
    notify_new_report       INTEGER NOT NULL DEFAULT 1,
    notify_inactivity       INTEGER NOT NULL DEFAULT 1,
    notify_goals            INTEGER NOT NULL DEFAULT 1,
    notify_training         INTEGER NOT NULL DEFAULT 1,
    notify_messages         INTEGER NOT NULL DEFAULT 1,
    training_time           TEXT NOT NULL DEFAULT '09:00',
    friend_code             TEXT NOT NULL UNIQUE,
    email_verified          INTEGER NOT NULL DEFAULT 0,
    verification_token_hash TEXT,
    verification_expires_at INTEGER,
    verification_sent_at    INTEGER,
    is_admin                INTEGER NOT NULL DEFAULT 0,
    password_reset_token_hash TEXT,
    password_reset_expires_at INTEGER,
    password_reset_sent_at   INTEGER,
    created_at              TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL,
    ip         TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);

CREATE TABLE IF NOT EXISTS login_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    email      TEXT,
    ip         TEXT,
    user_agent TEXT,
    success    INTEGER NOT NULL,
    method     TEXT NOT NULL DEFAULT 'password',
    reason     TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_events_user
    ON login_events (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS pdf_jobs (
    id                  TEXT PRIMARY KEY,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status              TEXT NOT NULL,
    confirm_sex_change  INTEGER NOT NULL DEFAULT 0,
    source_filename     TEXT,
    file_path           TEXT,
    error               TEXT,
    error_code          TEXT,
    error_details       TEXT,
    measurement_id      INTEGER,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pdf_jobs_user ON pdf_jobs (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_low   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_high  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_conversations_pair
    ON conversations (user_low, user_high);

CREATE TABLE IF NOT EXISTS conversation_reads (
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_read_at    TEXT NOT NULL,
    PRIMARY KEY (conversation_id, user_id)
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    text            TEXT,
    edited_at       TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_messages_conversation
    ON chat_messages (conversation_id, id DESC);

CREATE TABLE IF NOT EXISTS chat_attachments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id    INTEGER NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    uploader_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind          TEXT NOT NULL,
    mime          TEXT NOT NULL,
    original_name TEXT,
    size_bytes    INTEGER NOT NULL,
    width         INTEGER,
    height        INTEGER,
    duration_ms   INTEGER,
    stored_name   TEXT NOT NULL,
    view_once     INTEGER NOT NULL DEFAULT 0,
    viewed_at     TEXT,
    viewed_by     INTEGER,
    created_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_attachments_message
    ON chat_attachments (message_id);

CREATE TABLE IF NOT EXISTS chat_message_hides (
    message_id INTEGER NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    hidden_at  TEXT NOT NULL,
    PRIMARY KEY (message_id, user_id)
);

CREATE TABLE IF NOT EXISTS training_days (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    weekday INTEGER NOT NULL,
    PRIMARY KEY (user_id, weekday)
);

CREATE TABLE IF NOT EXISTS notification_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,
    dedupe_key TEXT NOT NULL,
    sent_at    TEXT NOT NULL,
    UNIQUE (user_id, kind, dedupe_key)
);

CREATE TABLE IF NOT EXISTS push_subscriptions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    endpoint     TEXT NOT NULL UNIQUE,
    p256dh       TEXT NOT NULL,
    auth         TEXT NOT NULL,
    user_agent   TEXT,
    created_at   TEXT NOT NULL,
    last_used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_push_subscriptions_user
    ON push_subscriptions (user_id);

CREATE TABLE IF NOT EXISTS ai_insights (
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,
    input_hash   TEXT NOT NULL,
    content      TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, kind)
);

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
    if "birth_date" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN birth_date TEXT")
    if "partner_id" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN partner_id INTEGER")
    if "goal_weight_kg" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN goal_weight_kg REAL")
    if "goal_body_fat_pct" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN goal_body_fat_pct REAL")
    if "goal_muscle_mass_kg" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN goal_muscle_mass_kg REAL")
    for column, definition in (
        ("notify_new_report", "INTEGER NOT NULL DEFAULT 1"),
        ("notify_inactivity", "INTEGER NOT NULL DEFAULT 1"),
        ("notify_goals", "INTEGER NOT NULL DEFAULT 1"),
        ("notify_training", "INTEGER NOT NULL DEFAULT 1"),
        ("notify_messages", "INTEGER NOT NULL DEFAULT 1"),
        ("training_time", "TEXT NOT NULL DEFAULT '09:00'"),
    ):
        if column not in user_columns:
            conn.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")
    if "is_admin" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")
    if "password_reset_token_hash" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN password_reset_token_hash TEXT")
    if "password_reset_expires_at" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN password_reset_expires_at INTEGER")
    if "password_reset_sent_at" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN password_reset_sent_at INTEGER")
    training_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(training_days)")
    }
    if "time" not in training_columns:
        conn.execute("ALTER TABLE training_days ADD COLUMN time TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_users_verification ON users (verification_token_hash)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_users_reset ON users (password_reset_token_hash)"
    )

    session_columns = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "ip" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN ip TEXT")
    if "user_agent" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN user_agent TEXT")

    job_columns = {row["name"] for row in conn.execute("PRAGMA table_info(pdf_jobs)")}
    if job_columns:
        if "source_filename" not in job_columns:
            conn.execute("ALTER TABLE pdf_jobs ADD COLUMN source_filename TEXT")
        if "file_path" not in job_columns:
            conn.execute("ALTER TABLE pdf_jobs ADD COLUMN file_path TEXT")

    attachment_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(chat_attachments)")
    }
    if "view_once" not in attachment_columns:
        conn.execute(
            "ALTER TABLE chat_attachments ADD COLUMN view_once INTEGER NOT NULL DEFAULT 0"
        )
    if "viewed_at" not in attachment_columns:
        conn.execute("ALTER TABLE chat_attachments ADD COLUMN viewed_at TEXT")
    if "viewed_by" not in attachment_columns:
        conn.execute("ALTER TABLE chat_attachments ADD COLUMN viewed_by INTEGER")
    if "duration_ms" not in attachment_columns:
        conn.execute("ALTER TABLE chat_attachments ADD COLUMN duration_ms INTEGER")
    message_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(chat_messages)")
    }
    if "edited_at" not in message_columns:
        conn.execute("ALTER TABLE chat_messages ADD COLUMN edited_at TEXT")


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


def set_user_birth_date(user_id: int, birth_date: str | None) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            "UPDATE users SET birth_date = ? WHERE id = ?", (birth_date, user_id)
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_user_partner(user_id: int, partner_id: int | None) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            "UPDATE users SET partner_id = ? WHERE id = ?", (partner_id, user_id)
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_user_goals(
    user_id: int,
    weight_kg: float | None,
    body_fat_pct: float | None,
    muscle_mass_kg: float | None,
) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET goal_weight_kg = ?,
                   goal_body_fat_pct = ?,
                   goal_muscle_mass_kg = ?
             WHERE id = ?
            """,
            (weight_kg, body_fat_pct, muscle_mass_kg, user_id),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_notification_settings(
    user_id: int,
    *,
    new_report: bool,
    inactivity: bool,
    goals: bool,
    training: bool,
    training_time: str,
    messages: bool = True,
) -> dict[str, Any]:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET notify_new_report = ?,
                   notify_inactivity = ?,
                   notify_goals = ?,
                   notify_training = ?,
                   notify_messages = ?,
                   training_time = ?
             WHERE id = ?
            """,
            (
                1 if new_report else 0,
                1 if inactivity else 0,
                1 if goals else 0,
                1 if training else 0,
                1 if messages else 0,
                training_time,
                user_id,
            ),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    assert row is not None
    return dict(row)


def set_training_days(user_id: int, weekdays: list[int]) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM training_days WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT INTO training_days (user_id, weekday) VALUES (?, ?)",
            [(user_id, day) for day in sorted(set(weekdays)) if 0 <= day <= 6],
        )


def training_days(user_id: int) -> list[int]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT weekday FROM training_days WHERE user_id = ? ORDER BY weekday",
            (user_id,),
        ).fetchall()
    return [int(row["weekday"]) for row in rows]


def training_schedule(user_id: int) -> dict[int, str]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT weekday, time FROM training_days
             WHERE user_id = ? ORDER BY weekday
            """,
            (user_id,),
        ).fetchall()
    return {
        int(row["weekday"]): row["time"]
        for row in rows
        if row["time"]
    }


def set_training_schedule(user_id: int, entries: list[tuple[int, str]]) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM training_days WHERE user_id = ?", (user_id,))
        conn.executemany(
            "INSERT INTO training_days (user_id, weekday, time) VALUES (?, ?, ?)",
            [
                (user_id, weekday, time)
                for weekday, time in sorted(set(entries))
                if 0 <= weekday <= 6
            ],
        )


def list_notification_recipients() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT u.*
              FROM users u
              JOIN push_subscriptions p ON p.user_id = u.id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_push_subscription(
    user_id: int,
    endpoint: str,
    p256dh: str,
    auth_key: str,
    user_agent: str | None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO push_subscriptions
                (user_id, endpoint, p256dh, auth, user_agent, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                user_id = excluded.user_id,
                p256dh = excluded.p256dh,
                auth = excluded.auth,
                user_agent = excluded.user_agent
            """,
            (user_id, endpoint, p256dh, auth_key, user_agent, _now()),
        )


def delete_push_subscription(user_id: int, endpoint: str) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
            (user_id, endpoint),
        )
    return cursor.rowcount > 0


def delete_push_subscription_by_endpoint(endpoint: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM push_subscriptions WHERE endpoint = ?", (endpoint,))


def list_push_subscriptions(user_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM push_subscriptions WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def count_push_subscriptions(user_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM push_subscriptions WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return int(row["n"]) if row else 0


def touch_push_subscription(endpoint: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE push_subscriptions SET last_used_at = ? WHERE endpoint = ?",
            (_now(), endpoint),
        )


def claim_notification(user_id: int, kind: str, dedupe_key: str) -> bool:
    """Reserve one notification so it is sent at most once."""
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO notification_log
                (user_id, kind, dedupe_key, sent_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, kind, dedupe_key, _now()),
        )
        return cursor.rowcount > 0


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


def create_session(
    token_hash: str,
    user_id: int,
    expires_at: int,
    ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO sessions
                (token_hash, user_id, expires_at, ip, user_agent, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (token_hash, user_id, expires_at, ip, user_agent, _now()),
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


def delete_sessions_for_user(user_id: int, except_token_hash: str | None = None) -> int:
    with connect() as conn:
        if except_token_hash:
            cursor = conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?",
                (user_id, except_token_hash),
            )
        else:
            cursor = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return cursor.rowcount


def list_sessions(user_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT created_at, expires_at, ip, user_agent
              FROM sessions
             WHERE user_id = ?
             ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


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


# ---------------------------------------------------------------------------
# Password reset, admin, audit log and background jobs
# ---------------------------------------------------------------------------


def save_password_reset_token(user_id: int, token_hash: str, expires_at: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET password_reset_token_hash = ?,
                   password_reset_expires_at = ?,
                   password_reset_sent_at = ?
             WHERE id = ?
            """,
            (token_hash, expires_at, int(time.time()), user_id),
        )


def find_user_by_password_reset(token_hash: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM users
             WHERE password_reset_token_hash = ? AND password_reset_expires_at > ?
            """,
            (token_hash, int(time.time())),
        ).fetchone()
    return dict(row) if row else None


def set_password(user_id: int, password_hash: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            UPDATE users
               SET password_hash = ?,
                   password_reset_token_hash = NULL,
                   password_reset_expires_at = NULL
             WHERE id = ?
            """,
            (password_hash, user_id),
        )


def search_users(query: str = "", limit: int = 50) -> list[dict[str, Any]]:
    pattern = f"%{query.strip()}%"
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, email, display_name, avatar_url, sex, friend_code,
                   email_verified, is_admin, created_at
              FROM users
             WHERE email LIKE ? OR display_name LIKE ? OR friend_code = ?
             ORDER BY created_at DESC, id DESC
             LIMIT ?
            """,
            (pattern, pattern, query.strip().upper(), limit),
        ).fetchall()
    return [dict(row) for row in rows]


def set_admin(user_id: int, is_admin: bool) -> dict[str, Any] | None:
    with connect() as conn:
        conn.execute(
            "UPDATE users SET is_admin = ? WHERE id = ?",
            (1 if is_admin else 0, user_id),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def count_measurements(user_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM measurements WHERE user_id = ?", (user_id,)
        ).fetchone()
    return int(row["n"]) if row else 0


def record_login_event(
    *,
    user_id: int | None,
    email: str | None,
    ip: str | None,
    user_agent: str | None,
    success: bool,
    method: str = "password",
    reason: str | None = None,
) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO login_events
                (user_id, email, ip, user_agent, success, method, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                email,
                ip,
                (user_agent or "")[:300] or None,
                1 if success else 0,
                method,
                reason,
                _now(),
            ),
        )


def list_login_events(
    user_id: int | None = None, limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    with connect() as conn:
        if user_id is None:
            rows = conn.execute(
                """
                SELECT le.*, u.display_name
                  FROM login_events le
                  LEFT JOIN users u ON u.id = le.user_id
                 ORDER BY le.created_at DESC, le.id DESC
                 LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT le.*, u.display_name
                  FROM login_events le
                  LEFT JOIN users u ON u.id = le.user_id
                 WHERE le.user_id = ?
                 ORDER BY le.created_at DESC, le.id DESC
                 LIMIT ? OFFSET ?
                """,
                (user_id, limit, offset),
            ).fetchall()
    return [dict(row) for row in rows]


def create_pdf_job(
    job_id: str,
    user_id: int,
    confirm_sex_change: bool,
    source_filename: str | None = None,
    file_path: str | None = None,
) -> dict[str, Any]:
    now = _now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO pdf_jobs
                (id, user_id, status, confirm_sex_change, source_filename,
                 file_path, created_at, updated_at)
            VALUES (?, ?, 'pending', ?, ?, ?, ?, ?)
            """,
            (
                job_id,
                user_id,
                1 if confirm_sex_change else 0,
                source_filename,
                file_path,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM pdf_jobs WHERE id = ?", (job_id,)).fetchone()
    assert row is not None
    return _row_to_job(row)


def update_pdf_job(job_id: str, **fields: Any) -> None:
    allowed = {"status", "error", "error_code", "error_details", "measurement_id"}
    payload = {key: value for key, value in fields.items() if key in allowed}
    payload["updated_at"] = _now()
    assignments = ", ".join(f"{key} = :{key}" for key in payload)
    payload["id"] = job_id
    with connect() as conn:
        conn.execute(f"UPDATE pdf_jobs SET {assignments} WHERE id = :id", payload)


def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    raw = data.get("error_details")
    data["error_details"] = json.loads(raw) if raw else None
    data["confirm_sex_change"] = bool(data.get("confirm_sex_change"))
    return data


def get_pdf_job(job_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM pdf_jobs WHERE id = ?", (job_id,)).fetchone()
    return _row_to_job(row) if row else None


# ---------------------------------------------------------------------------
# Chats
# ---------------------------------------------------------------------------

_MESSAGE_SELECT = """
SELECT m.id, m.conversation_id, m.sender_id, m.text, m.edited_at, m.created_at,
       u.display_name AS sender_name,
       a.id AS attachment_id, a.kind AS attachment_kind, a.mime AS attachment_mime,
       a.width AS attachment_width, a.height AS attachment_height,
       a.size_bytes AS attachment_size, a.view_once AS attachment_view_once,
       a.viewed_at AS attachment_viewed_at,
       a.duration_ms AS attachment_duration_ms
  FROM chat_messages m
  JOIN users u ON u.id = m.sender_id
  LEFT JOIN chat_attachments a ON a.message_id = m.id
"""


def get_or_create_conversation(user_a: int, user_b: int) -> dict[str, Any]:
    low, high = sorted((user_a, user_b))
    now = _now()
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE user_low = ? AND user_high = ?",
            (low, high),
        ).fetchone()
        if row is None:
            cursor = conn.execute(
                """
                INSERT INTO conversations (user_low, user_high, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (low, high, now, now),
            )
            row = conn.execute(
                "SELECT * FROM conversations WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
    assert row is not None
    return dict(row)


def get_conversation(conversation_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        ).fetchone()
    return dict(row) if row else None


def conversation_for_user(
    conversation_id: int, user_id: int
) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT * FROM conversations
             WHERE id = ? AND (user_low = ? OR user_high = ?)
            """,
            (conversation_id, user_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def list_conversations_for_user(user_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, u.id AS peer_id, u.display_name AS peer_name,
                   u.avatar_url AS peer_avatar
              FROM conversations c
              JOIN users u
                ON u.id = CASE WHEN c.user_low = ? THEN c.user_high ELSE c.user_low END
             WHERE c.user_low = ? OR c.user_high = ?
             ORDER BY c.updated_at DESC, c.id DESC
            """,
            (user_id, user_id, user_id),
        ).fetchall()
    return [dict(row) for row in rows]


def last_chat_message(conversation_id: int, user_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            _MESSAGE_SELECT
            + """
             WHERE m.conversation_id = ?
               AND NOT EXISTS (
                   SELECT 1 FROM chat_message_hides h
                    WHERE h.message_id = m.id AND h.user_id = ?
               )
             ORDER BY m.id DESC LIMIT 1
            """,
            (conversation_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def unread_count(conversation_id: int, user_id: int) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS n
              FROM chat_messages m
             WHERE m.conversation_id = ?
               AND m.sender_id <> ?
               AND NOT EXISTS (
                   SELECT 1 FROM chat_message_hides h
                    WHERE h.message_id = m.id AND h.user_id = ?
               )
               AND m.created_at > COALESCE(
                   (SELECT last_read_at FROM conversation_reads r
                     WHERE r.conversation_id = ? AND r.user_id = ?),
                   ''
               )
            """,
            (conversation_id, user_id, user_id, conversation_id, user_id),
        ).fetchone()
    return int(row["n"]) if row else 0


def mark_conversation_read(conversation_id: int, user_id: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO conversation_reads (conversation_id, user_id, last_read_at)
            VALUES (?, ?, ?)
            ON CONFLICT(conversation_id, user_id)
            DO UPDATE SET last_read_at = excluded.last_read_at
            """,
            (conversation_id, user_id, _now()),
        )


def create_chat_message(
    conversation_id: int, sender_id: int, text: str | None
) -> dict[str, Any]:
    now = _now()
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO chat_messages (conversation_id, sender_id, text, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, sender_id, text, now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
        row = conn.execute(
            _MESSAGE_SELECT + " WHERE m.id = ?", (cursor.lastrowid,)
        ).fetchone()
    assert row is not None
    return dict(row)


def list_chat_messages(
    conversation_id: int,
    user_id: int,
    before_id: int | None = None,
    limit: int = 30,
) -> tuple[list[dict[str, Any]], bool]:
    base = (
        _MESSAGE_SELECT
        + """
         WHERE m.conversation_id = ?
           AND NOT EXISTS (
               SELECT 1 FROM chat_message_hides h
                WHERE h.message_id = m.id AND h.user_id = ?
           )
        """
    )
    with connect() as conn:
        if before_id is None:
            rows = conn.execute(
                base + " ORDER BY m.id DESC LIMIT ?",
                (conversation_id, user_id, limit + 1),
            ).fetchall()
        else:
            rows = conn.execute(
                base + " AND m.id < ? ORDER BY m.id DESC LIMIT ?",
                (conversation_id, user_id, before_id, limit + 1),
            ).fetchall()
    has_more = len(rows) > limit
    selected = list(rows[:limit])
    selected.reverse()
    return [dict(row) for row in selected], has_more


def add_chat_attachment(
    *,
    message_id: int,
    uploader_id: int,
    kind: str,
    mime: str,
    original_name: str | None,
    size_bytes: int,
    width: int | None,
    height: int | None,
    stored_name: str,
    view_once: bool = False,
    duration_ms: int | None = None,
) -> dict[str, Any]:
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO chat_attachments
                (message_id, uploader_id, kind, mime, original_name, size_bytes,
                 width, height, duration_ms, stored_name, view_once, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_id,
                uploader_id,
                kind,
                mime,
                original_name,
                size_bytes,
                width,
                height,
                duration_ms,
                stored_name,
                1 if view_once else 0,
                _now(),
            ),
        )
        row = conn.execute(
            "SELECT * FROM chat_attachments WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    assert row is not None
    return dict(row)


def get_chat_attachment(attachment_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT a.*, m.conversation_id, m.sender_id
              FROM chat_attachments a
              JOIN chat_messages m ON m.id = a.message_id
             WHERE a.id = ?
            """,
            (attachment_id,),
        ).fetchone()
    return dict(row) if row else None


def edit_chat_message(
    message_id: int, sender_id: int, text: str
) -> dict[str, Any] | None:
    with connect() as conn:
        cursor = conn.execute(
            """
            UPDATE chat_messages
               SET text = ?, edited_at = ?
             WHERE id = ? AND sender_id = ?
            """,
            (text, _now(), message_id, sender_id),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            _MESSAGE_SELECT + " WHERE m.id = ?", (message_id,)
        ).fetchone()
    return dict(row) if row else None


def get_chat_message(message_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            _MESSAGE_SELECT + " WHERE m.id = ?", (message_id,)
        ).fetchone()
    return dict(row) if row else None


def delete_chat_message(message_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM chat_messages WHERE id = ?", (message_id,))


def hide_chat_message(message_id: int, user_id: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO chat_message_hides (message_id, user_id, hidden_at)
            VALUES (?, ?, ?)
            ON CONFLICT(message_id, user_id) DO NOTHING
            """,
            (message_id, user_id, _now()),
        )


def claim_view_once(attachment_id: int, viewer_id: int) -> bool:
    """Atomically mark a one-time attachment as opened. False if already used."""
    with connect() as conn:
        cursor = conn.execute(
            """
            UPDATE chat_attachments
               SET viewed_at = ?, viewed_by = ?
             WHERE id = ? AND view_once = 1 AND viewed_at IS NULL
            """,
            (_now(), viewer_id, attachment_id),
        )
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# AI insights
# ---------------------------------------------------------------------------


def get_ai_insight(user_id: int, kind: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM ai_insights WHERE user_id = ? AND kind = ?",
            (user_id, kind),
        ).fetchone()
    return dict(row) if row else None


def save_ai_insight(
    user_id: int, kind: str, input_hash: str, content: str
) -> dict[str, Any]:
    now = _now()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO ai_insights (user_id, kind, input_hash, content, generated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id, kind) DO UPDATE SET
                input_hash = excluded.input_hash,
                content = excluded.content,
                generated_at = excluded.generated_at
            """,
            (user_id, kind, input_hash, content, now),
        )
        row = conn.execute(
            "SELECT * FROM ai_insights WHERE user_id = ? AND kind = ?",
            (user_id, kind),
        ).fetchone()
    assert row is not None
    return dict(row)
