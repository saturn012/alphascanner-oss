"""SQLite schema shared by all stages.

One file holds the whole pipeline: raw messages, parsed mentions, candidates,
market snapshots, scores, price ticks and paper positions. Every stage only
appends or upserts its own tables, so stages can be re-run independently.
"""

from __future__ import annotations

import sqlite3

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_key TEXT NOT NULL,
        chat_title TEXT,
        category TEXT,
        msg_id INTEGER NOT NULL,
        ts INTEGER NOT NULL,
        sender_id TEXT,
        sender_name TEXT,
        is_bot INTEGER NOT NULL DEFAULT 0,
        reply_to INTEGER,
        text TEXT NOT NULL DEFAULT '',
        collected_at INTEGER NOT NULL,
        UNIQUE(chat_key, msg_id)
    )""",
    """CREATE TABLE IF NOT EXISTS mentions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_id INTEGER NOT NULL,
        chain TEXT NOT NULL,
        ca TEXT NOT NULL,
        ticker TEXT,
        chat_key TEXT NOT NULL,
        ts INTEGER NOT NULL,
        sender_name TEXT,
        from_bot INTEGER NOT NULL DEFAULT 0,
        is_first INTEGER NOT NULL DEFAULT 0,
        UNIQUE(message_id, ca)
    )""",
    """CREATE TABLE IF NOT EXISTS candidates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chain TEXT NOT NULL,
        ca TEXT NOT NULL,
        ticker TEXT,
        first_seen_ts INTEGER NOT NULL,
        first_chat_key TEXT,
        first_caller TEXT,
        UNIQUE(chain, ca)
    )""",
    """CREATE TABLE IF NOT EXISTS snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        candidate_id INTEGER NOT NULL,
        ts INTEGER NOT NULL,
        source TEXT NOT NULL,
        price_usd REAL,
        liquidity_usd REAL,
        market_cap REAL,
        volume_1h REAL,
        buys_1h INTEGER,
        sells_1h INTEGER,
        price_change_1h REAL,
        honeypot TEXT NOT NULL DEFAULT 'unknown'
    )""",
    """CREATE TABLE IF NOT EXISTS scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        candidate_id INTEGER NOT NULL,
        decided_at INTEGER NOT NULL,
        snapshot_id INTEGER,
        quality REAL NOT NULL,
        actionability REAL NOT NULL,
        confidence REAL NOT NULL,
        route TEXT NOT NULL,
        reasons_json TEXT NOT NULL,
        rule_version TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS prices (
        chain TEXT NOT NULL,
        ca TEXT NOT NULL,
        ts INTEGER NOT NULL,
        price REAL NOT NULL,
        PRIMARY KEY (chain, ca, ts)
    )""",
    """CREATE TABLE IF NOT EXISTS paper_positions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        grp TEXT NOT NULL,
        candidate_id INTEGER NOT NULL,
        chain TEXT NOT NULL,
        ca TEXT NOT NULL,
        signal_ts INTEGER NOT NULL,
        opened_at INTEGER NOT NULL,
        entry_price REAL NOT NULL,
        usd_in REAL NOT NULL,
        sellability TEXT NOT NULL DEFAULT 'unknown',
        state_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        closed_at INTEGER,
        exit_reason TEXT,
        r REAL,
        UNIQUE(run_id, grp, candidate_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_mentions_ca_ts ON mentions(chain, ca, ts)",
    "CREATE INDEX IF NOT EXISTS idx_snapshots_cand_ts ON snapshots(candidate_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_scores_cand ON scores(candidate_id, decided_at)",
]


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=20000")
    for stmt in SCHEMA:
        conn.execute(stmt)
    conn.commit()
    return conn


def get_state(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_state(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO state(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
