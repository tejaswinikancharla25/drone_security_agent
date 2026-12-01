"""
SQLite database connection, initialization, and settings helpers.
Uses parameterized queries throughout to prevent SQL injection.
"""

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from typing import Any, Dict, Optional

import config

logger = logging.getLogger(__name__)

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


@contextmanager
def get_db_connection(db_path: Optional[str] = None):
    """
    Context manager yielding a SQLite connection with row_factory=sqlite3.Row
    and foreign keys enabled. Automatically commits or rolls back on error.
    """
    target_path = db_path or config.DATABASE_PATH
    parent_dir = os.path.dirname(target_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(target_path, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        logger.error("Database transaction failed: %s", exc)
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    """Create database tables, indexes, and default settings if missing."""
    with open(SCHEMA_PATH, "r", encoding="utf-8") as schema_file:
        schema_sql = schema_file.read()

    with get_db_connection(db_path) as conn:
        if (db_path or config.DATABASE_PATH) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(schema_sql)
        # Seed default settings if not present
        for key, value in config.DEFAULT_SECURITY_SETTINGS.items():
            conn.execute(
                """
                INSERT OR IGNORE INTO system_settings (setting_key, setting_value)
                VALUES (?, ?)
                """,
                (key, json.dumps(value)),
            )
    logger.info("Initialized SQLite database at %s", db_path or config.DATABASE_PATH)


def get_setting(key: str, default: Any = None, db_path: Optional[str] = None) -> Any:
    """Fetch a JSON-encoded setting value from SQLite."""
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT setting_value FROM system_settings WHERE setting_key = ?",
            (key,),
        ).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["setting_value"])
        except (json.JSONDecodeError, TypeError):
            return row["setting_value"]


def set_setting(key: str, value: Any, db_path: Optional[str] = None) -> None:
    """Persist a JSON-encoded setting value into SQLite."""
    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO system_settings (setting_key, setting_value)
            VALUES (?, ?)
            ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
            """,
            (key, json.dumps(value)),
        )


def get_all_settings(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Return all security settings merged with defaults."""
    settings = dict(config.DEFAULT_SECURITY_SETTINGS)
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT setting_key, setting_value FROM system_settings"
        ).fetchall()
        for row in rows:
            try:
                settings[row["setting_key"]] = json.loads(row["setting_value"])
            except (json.JSONDecodeError, TypeError):
                settings[row["setting_key"]] = row["setting_value"]
    return settings


def reset_and_seed_check(db_path: Optional[str] = None) -> bool:
    """Return True if video_frames table is empty (needs initial sample seeding)."""
    with get_db_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM video_frames").fetchone()
        return (row["cnt"] if row else 0) == 0
