#!/usr/bin/env python3
"""تخزين بوت الأسئلة: الأعضاء، الأدمنز، الحظر، وإعدادات كل مستخدم (SQLite)."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path


class Storage:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS users (
                    user_id       INTEGER PRIMARY KEY,
                    username      TEXT,
                    first_name    TEXT,
                    last_name     TEXT,
                    first_seen    INTEGER NOT NULL,
                    last_seen     INTEGER NOT NULL,
                    banned        INTEGER NOT NULL DEFAULT 0,
                    quizzes_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS admins (
                    user_id  INTEGER PRIMARY KEY,
                    added_by INTEGER,
                    added_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    user_id INTEGER PRIMARY KEY,
                    data    TEXT NOT NULL
                );
                """
            )

    # ---------------------------------------------------------- الأعضاء
    def register_user(self, user_id: int, username: str | None,
                      first_name: str | None, last_name: str | None) -> tuple[dict, bool]:
        """يسجّل العضو أو يحدّث بياناته. يرجع (سجل العضو، هل هو جديد؟)."""
        now = int(time.time())
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO users (user_id, username, first_name, last_name,"
                    " first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, username, first_name, last_name, now, now),
                )
                is_new = True
            else:
                self._conn.execute(
                    "UPDATE users SET username = ?, first_name = ?, last_name = ?,"
                    " last_seen = ? WHERE user_id = ?",
                    (username, first_name, last_name, now, user_id),
                )
                is_new = False
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return dict(row), is_new

    def get_user(self, user_id: int) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return dict(row) if row else None

    def find_user_by_username(self, username: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE lower(username) = lower(?)",
                (username.lstrip("@"),),
            ).fetchone()
        return dict(row) if row else None

    def list_users(self, limit: int = 10, offset: int = 0,
                   banned: bool | None = None) -> list[dict]:
        query = "SELECT * FROM users"
        params: list = []
        if banned is not None:
            query += " WHERE banned = ?"
            params.append(1 if banned else 0)
        query += " ORDER BY first_seen DESC LIMIT ? OFFSET ?"
        params += [limit, offset]
        with self._lock:
            rows = self._conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def count_users(self, banned: bool | None = None) -> int:
        query = "SELECT COUNT(*) AS c FROM users"
        params: list = []
        if banned is not None:
            query += " WHERE banned = ?"
            params.append(1 if banned else 0)
        with self._lock:
            return self._conn.execute(query, params).fetchone()["c"]

    def set_banned(self, user_id: int, banned: bool) -> bool:
        """يحظر/يفك حظر عضو. يرجع True لو العضو موجود أصلًا."""
        now = int(time.time())
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE users SET banned = ? WHERE user_id = ?",
                (1 if banned else 0, user_id),
            )
            if cur.rowcount == 0 and banned:
                # حظر استباقي لآي دي لسه ما دخلش البوت
                self._conn.execute(
                    "INSERT INTO users (user_id, first_seen, last_seen, banned)"
                    " VALUES (?, ?, ?, 1)",
                    (user_id, now, now),
                )
                return True
            return cur.rowcount > 0

    def add_quizzes(self, user_id: int, count: int) -> None:
        if count <= 0:
            return
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET quizzes_count = quizzes_count + ? WHERE user_id = ?",
                (count, user_id),
            )

    def stats(self, new_since: int, active_since: int) -> dict:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN first_seen >= ? THEN 1 ELSE 0 END) AS new_count,
                    SUM(CASE WHEN last_seen >= ? THEN 1 ELSE 0 END) AS active_count,
                    SUM(banned) AS banned_count,
                    COALESCE(SUM(quizzes_count), 0) AS quizzes_total
                FROM users
                """,
                (new_since, active_since),
            ).fetchone()
        return {k: (row[k] or 0) for k in row.keys()}

    # ---------------------------------------------------------- الأدمنز
    def is_admin(self, user_id: int, owner_id: int | None) -> bool:
        if owner_id is not None and user_id == owner_id:
            return True
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row is not None

    def list_admins(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT a.user_id, a.added_by, a.added_at,
                       u.username, u.first_name, u.last_name
                FROM admins a LEFT JOIN users u ON u.user_id = a.user_id
                ORDER BY a.added_at
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def add_admin(self, user_id: int, added_by: int) -> bool:
        """يضيف أدمن. يرجع False لو هو أدمن أصلًا."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO admins (user_id, added_by, added_at)"
                " VALUES (?, ?, ?)",
                (user_id, added_by, int(time.time())),
            )
            return cur.rowcount > 0

    def remove_admin(self, user_id: int) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM admins WHERE user_id = ?", (user_id,)
            )
            return cur.rowcount > 0

    # ---------------------------------------------------------- الإعدادات
    def get_settings(self, user_id: int, defaults: dict) -> dict:
        with self._lock:
            row = self._conn.execute(
                "SELECT data FROM settings WHERE user_id = ?", (user_id,)
            ).fetchone()
        settings = dict(defaults)
        if row:
            try:
                settings.update(json.loads(row["data"]))
            except ValueError:
                pass
        return settings

    def save_settings(self, user_id: int, settings: dict) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO settings (user_id, data) VALUES (?, ?)"
                " ON CONFLICT(user_id) DO UPDATE SET data = excluded.data",
                (user_id, json.dumps(settings, ensure_ascii=False)),
            )
