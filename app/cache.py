# ================================================================
# app/cache.py
# ================================================================
# Tiny SQLite cache so we don't re-spend Gemini's free quota on
# every page load.
#
#   * article_summaries — one row per story (short + full summary)
#   * discussion_summaries — keyed by story + comment count, so the
#     Refresh button naturally regenerates when new comments arrive.
# ================================================================

from __future__ import annotations

import json
import os
import sqlite3
from typing import Any

from config import Config


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(Config.CACHE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(Config.CACHE_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS article_summaries (
                story_id   TEXT PRIMARY KEY,
                short      TEXT,
                full       TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS discussion_summaries (
                story_id     TEXT NOT NULL,
                num_comments INTEGER NOT NULL,
                summary      TEXT,
                created_at   TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (story_id, num_comments)
            )
            """
        )


def get_article_summary(story_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT short, full FROM article_summaries WHERE story_id = ?",
            (story_id,),
        ).fetchone()
    return {"short": row["short"], "full": row["full"]} if row else None


def save_article_summary(story_id: str, short: str, full: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO article_summaries (story_id, short, full) "
            "VALUES (?, ?, ?)",
            (story_id, short, full),
        )


def get_discussion_summary(story_id: str, num_comments: int) -> str | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT summary FROM discussion_summaries "
            "WHERE story_id = ? AND num_comments = ?",
            (story_id, num_comments),
        ).fetchone()
    return row["summary"] if row else None


def save_discussion_summary(story_id: str, num_comments: int, summary: str) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO discussion_summaries "
            "(story_id, num_comments, summary) VALUES (?, ?, ?)",
            (story_id, num_comments, summary),
        )
