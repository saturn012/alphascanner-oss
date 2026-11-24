"""Telegram collector built on Telethon (user account, read-only).

What it does on each pass:

* opens ONE Telethon session (a process lock prevents two collectors from using
  the same session file at once — parallel use gets the session invalidated);
* for every chat listed in ``sources`` of the config, reads messages newer than
  the last stored ``msg_id`` (or the last ``initial_backfill_hours`` on the first
  pass) and inserts them additively;
* never sends anything to Telegram.

Sources are configured by you (see docs/SETUP.md). No source list ships with
this repository.
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ..db import get_state, set_state
from .store import RawMessage, insert_message

log = logging.getLogger(__name__)


def _norm(name: str | None) -> str:
    return "".join(ch for ch in str(name or "").lower() if ch.isalnum())


def is_bot_author(name: str | None, known_bots: list[str], sender_is_bot: bool = False) -> bool:
    if sender_is_bot:
        return True
    key = _norm(name)
    return bool(key) and any(key == _norm(b) or key.startswith(_norm(b) + "bot") for b in known_bots)


@contextmanager
def session_lock(session_path: str):
    """Exclusive, non-blocking lock next to the session file."""
    lock_path = f"{session_path}.lock"
    os.makedirs(os.path.dirname(os.path.abspath(lock_path)), exist_ok=True)
    fh = open(lock_path, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        fh.close()
        raise RuntimeError(f"another collector holds {lock_path}") from exc
    old_umask = os.umask(0o077)  # the session file is a login credential
    try:
        yield
    finally:
        os.umask(old_umask)
        for suffix in (".session", ".session-journal"):
            p = Path(session_path + suffix)
            if p.exists():
                p.chmod(0o600)
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()


def _last_id_key(chat_key: str) -> str:
    return f"collector:last_msg_id:{chat_key}"


def _sender_name(sender: Any) -> str | None:
    if sender is None:
        return None
    for attr in ("username", "title"):
        value = getattr(sender, attr, None)
        if value:
            return str(value)
    parts = [getattr(sender, "first_name", None), getattr(sender, "last_name", None)]
    joined = " ".join(p for p in parts if p)
    return joined or None


async def _collect_chat(client: Any, conn: sqlite3.Connection, source: dict[str, Any],
                        tg_cfg: dict[str, Any], known_bots: list[str]) -> int:
    chat_ref = source["chat"]
    chat_key = str(source.get("key") or chat_ref)
    entity = await client.get_entity(chat_ref)
    last_id = int(get_state(conn, _last_id_key(chat_key), "0") or 0)
    limit = int(tg_cfg.get("per_chat_limit") or 500)
    min_ts = int(time.time()) - int(tg_cfg.get("initial_backfill_hours") or 24) * 3600
    kwargs: dict[str, Any] = {"limit": limit, "reverse": True}
    if last_id:
        kwargs["min_id"] = last_id
    else:
        kwargs["offset_date"] = min_ts
    count = 0
    max_id = last_id
    async for msg in client.iter_messages(entity, **kwargs):
        sender = await msg.get_sender() if msg.sender_id else None
        name = _sender_name(sender)
        raw = RawMessage(
            chat_key=chat_key, msg_id=int(msg.id), ts=int(msg.date.timestamp()),
            text=msg.message or "", chat_title=getattr(entity, "title", None),
            category=source.get("category"), sender_id=str(msg.sender_id) if msg.sender_id else None,
            sender_name=name,
            is_bot=is_bot_author(name, known_bots, bool(getattr(sender, "bot", False))),
            reply_to=getattr(msg, "reply_to_msg_id", None),
        )
        count += int(insert_message(conn, raw))
        max_id = max(max_id, int(msg.id))
    set_state(conn, _last_id_key(chat_key), str(max_id))
    conn.commit()
    return count


async def collect_once(cfg: dict[str, Any], conn: sqlite3.Connection) -> dict[str, int]:
    try:
        from telethon import TelegramClient
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise SystemExit("telethon is not installed: pip install '.[telegram]'") from exc
    tg = cfg["telegram"]
    if not tg.get("api_id") or not tg.get("api_hash"):
        raise SystemExit("telegram.api_id / telegram.api_hash are empty (see docs/SETUP.md)")
    sources = [s for s in cfg.get("sources") or [] if s.get("enabled", True) and s.get("chat")]
    if not sources:
        raise SystemExit("no enabled sources in config (see docs/SETUP.md, 'Adding source chats')")
    known_bots = list(cfg["parser"].get("known_bots") or [])
    result: dict[str, int] = {}
    with session_lock(tg["session_path"]):
        client = TelegramClient(tg["session_path"], int(tg["api_id"]), tg["api_hash"])
        await client.connect()
        try:
            if not await client.is_user_authorized():
                raise SystemExit("Telegram session is not authorized: run `alphascanner login` first")
            for source in sources:
                key = str(source.get("key") or source["chat"])
                try:
                    result[key] = await _collect_chat(client, conn, source, tg, known_bots)
                except Exception as exc:  # keep other chats going
                    log.warning("collect_failed chat=%s error=%s", key, type(exc).__name__)
                    result[key] = -1
        finally:
            await client.disconnect()
    return result


async def login(cfg: dict[str, Any]) -> None:
    """Interactive first login: asks for phone and code, stores the session file."""
    from telethon import TelegramClient

    tg = cfg["telegram"]
    with session_lock(tg["session_path"]):
        client = TelegramClient(tg["session_path"], int(tg["api_id"]), tg["api_hash"])
        await client.start()
        me = await client.get_me()
        print(f"authorized (bot={bool(getattr(me, 'bot', False))}); session stored at {tg['session_path']}.session")
        await client.disconnect()


def run_collect(cfg: dict[str, Any], conn: sqlite3.Connection) -> dict[str, int]:
    return asyncio.run(collect_once(cfg, conn))


def run_login(cfg: dict[str, Any]) -> None:
    asyncio.run(login(cfg))
