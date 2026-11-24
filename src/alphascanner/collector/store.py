"""Writing raw messages into the ``messages`` table (shared by all collectors)."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class RawMessage:
    chat_key: str
    msg_id: int
    ts: int
    text: str
    chat_title: str | None = None
    category: str | None = None
    sender_id: str | None = None
    sender_name: str | None = None
    is_bot: bool = False
    reply_to: int | None = None


def insert_message(conn: sqlite3.Connection, msg: RawMessage, *, collected_at: int | None = None) -> bool:
    """Insert once; re-collecting the same (chat, msg_id) never overwrites history.

    Overwriting rows after the fact silently changes decision times (lesson #4 in
    docs/METHODOLOGY.md), so the collector is strictly additive.
    """
    cur = conn.execute(
        """INSERT OR IGNORE INTO messages(chat_key, chat_title, category, msg_id, ts, sender_id,
               sender_name, is_bot, reply_to, text, collected_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (msg.chat_key, msg.chat_title, msg.category, int(msg.msg_id), int(msg.ts), msg.sender_id,
         msg.sender_name, int(bool(msg.is_bot)), msg.reply_to, msg.text or "",
         int(collected_at if collected_at is not None else time.time())),
    )
    return cur.rowcount > 0
