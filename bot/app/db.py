from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    family_id INTEGER,
    consent_granted_at TEXT,
    consent_version TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guest_id INTEGER NOT NULL,
    family_id INTEGER,
    author_type TEXT NOT NULL CHECK (author_type IN ('adult', 'child')),
    touchpoint TEXT NOT NULL,
    emotion_score INTEGER NOT NULL CHECK (emotion_score BETWEEN 1 AND 5),
    tags TEXT NOT NULL DEFAULT '[]',
    text TEXT NOT NULL DEFAULT '',
    timestamp TEXT NOT NULL,
    consent_flag INTEGER NOT NULL DEFAULT 0 CHECK (consent_flag IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_progress', 'resolved')),
    reward TEXT NOT NULL,
    CHECK (
        (author_type = 'adult' AND emotion_score BETWEEN 1 AND 5)
        OR (author_type = 'child' AND emotion_score BETWEEN 1 AND 3)
    )
);

CREATE INDEX IF NOT EXISTS idx_feedback_timestamp ON feedback_events(timestamp);
CREATE INDEX IF NOT EXISTS idx_feedback_family ON feedback_events(family_id);
CREATE INDEX IF NOT EXISTS idx_feedback_author ON feedback_events(author_type);
"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize_schema(self) -> None:
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def ensure_user(self, user_id: int, timestamp: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO users(user_id, created_at, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO NOTHING
                """,
                (user_id, timestamp, timestamp),
            )

    def get_family_id(self, user_id: int) -> int | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT family_id FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row["family_id"] if row else None

    def set_family_id(self, user_id: int, family_id: int | None, timestamp: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO users(user_id, family_id, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    family_id = excluded.family_id,
                    updated_at = excluded.updated_at
                """,
                (user_id, family_id, timestamp, timestamp),
            )

    def grant_consent(self, user_id: int, version: str, timestamp: str) -> None:
        with self.connection() as connection:
            connection.execute(
                """
                INSERT INTO users(
                    user_id, consent_granted_at, consent_version, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    consent_granted_at = excluded.consent_granted_at,
                    consent_version = excluded.consent_version,
                    updated_at = excluded.updated_at
                """,
                (user_id, timestamp, version, timestamp, timestamp),
            )

    def has_consent(self, user_id: int) -> bool:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT consent_granted_at FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return bool(row and row["consent_granted_at"])

    def add_feedback(
        self,
        *,
        guest_id: int,
        family_id: int | None,
        author_type: str,
        touchpoint: str,
        emotion_score: int,
        tags: list[str],
        text: str,
        timestamp: str,
        consent_flag: bool,
        reward: str,
        status: str = "new",
    ) -> int:
        with self.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO feedback_events(
                    guest_id, family_id, author_type, touchpoint, emotion_score,
                    tags, text, timestamp, consent_flag, status, reward
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    guest_id,
                    family_id,
                    author_type,
                    touchpoint,
                    emotion_score,
                    json.dumps(tags, ensure_ascii=False),
                    text,
                    timestamp,
                    int(consent_flag),
                    status,
                    reward,
                ),
            )
            return int(cursor.lastrowid)

    def count_child_feedback(self, guest_id: int) -> int:
        with self.connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM feedback_events
                WHERE guest_id = ? AND author_type = 'child'
                """,
                (guest_id,),
            ).fetchone()
        return int(row["count"]) if row else 0

    def count_events(self) -> int:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM feedback_events"
            ).fetchone()
        return int(row["count"]) if row else 0
