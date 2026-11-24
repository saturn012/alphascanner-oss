"""Import messages from a JSONL file (one message object per line).

Used by the demo and for replaying exports. Required keys: ``chat_key``,
``msg_id``, ``ts``, ``text``. Optional: ``chat_title``, ``category``,
``sender_id``, ``sender_name``, ``is_bot``, ``reply_to``.
"""

from __future__ import annotations

import json
import sqlite3

from .store import RawMessage, insert_message


def import_jsonl(conn: sqlite3.Connection, path: str) -> dict[str, int]:
    inserted = skipped = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            msg = RawMessage(
                chat_key=str(obj["chat_key"]), msg_id=int(obj["msg_id"]), ts=int(obj["ts"]),
                text=str(obj.get("text") or ""), chat_title=obj.get("chat_title"),
                category=obj.get("category"), sender_id=obj.get("sender_id"),
                sender_name=obj.get("sender_name"), is_bot=bool(obj.get("is_bot")),
                reply_to=obj.get("reply_to"),
            )
            if insert_message(conn, msg, collected_at=msg.ts):
                inserted += 1
            else:
                skipped += 1
    conn.commit()
    return {"inserted": inserted, "skipped": skipped}
