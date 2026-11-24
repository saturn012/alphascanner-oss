"""Turn stored messages into mentions and candidates (first-call semantics).

* every (message, CA) pair becomes one row in ``mentions``;
* the first human mention of a CA creates the ``candidates`` row; its
  ``first_seen_ts`` is the signal time used by everything downstream;
* bot messages are recorded as mentions (``from_bot=1``) but never create or
  move a candidate: a bot card echoing a CA is not a call.

Messages are processed in arrival order (``messages.id``), not by ``ts``; the
watermark is stored in ``state`` so the step is incremental.
"""

from __future__ import annotations

import sqlite3

from ..db import get_state, set_state
from .calls import extract_calls

WATERMARK = "parser:last_message_rowid"


def parse_new_messages(conn: sqlite3.Connection, default_chain: str | None = None) -> dict[str, int]:
    last = int(get_state(conn, WATERMARK, "0") or 0)
    rows = conn.execute("SELECT * FROM messages WHERE id > ? ORDER BY id", (last,)).fetchall()
    n_mentions = n_candidates = 0
    for row in rows:
        for call in extract_calls(row["text"], default_chain):
            existing = conn.execute(
                "SELECT id, first_seen_ts FROM candidates WHERE chain=? AND ca=?", (call.chain, call.ca)
            ).fetchone()
            is_first = 0
            if not row["is_bot"]:
                if existing is None:
                    conn.execute(
                        """INSERT INTO candidates(chain, ca, ticker, first_seen_ts, first_chat_key, first_caller)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (call.chain, call.ca, call.ticker, row["ts"], row["chat_key"], row["sender_name"]),
                    )
                    n_candidates += 1
                    is_first = 1
                elif row["ts"] < existing["first_seen_ts"]:
                    # late-arriving older message: first-call time moves earlier, never later
                    conn.execute(
                        "UPDATE mentions SET is_first=0 WHERE chain=? AND ca=? AND is_first=1", (call.chain, call.ca)
                    )
                    conn.execute(
                        """UPDATE candidates SET first_seen_ts=?, first_chat_key=?, first_caller=?,
                               ticker=COALESCE(?, ticker) WHERE id=?""",
                        (row["ts"], row["chat_key"], row["sender_name"], call.ticker, existing["id"]),
                    )
                    is_first = 1
            cur = conn.execute(
                """INSERT OR IGNORE INTO mentions(message_id, chain, ca, ticker, chat_key, ts, sender_name,
                       from_bot, is_first) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (row["id"], call.chain, call.ca, call.ticker, row["chat_key"], row["ts"], row["sender_name"],
                 int(row["is_bot"]), is_first),
            )
            n_mentions += cur.rowcount
        last = row["id"]
    set_state(conn, WATERMARK, str(last))
    conn.commit()
    return {"messages": len(rows), "mentions": n_mentions, "new_candidates": n_candidates}
