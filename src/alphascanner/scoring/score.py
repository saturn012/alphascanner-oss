"""Quality / Actionability / Confidence scoring.

* **Quality (Q, 0-100)** — how the token looks: liquidity, turnover, order-flow
  imbalance, 1h momentum, caller track record.
* **Actionability (A, 0-100)** — can it be traded at all: liquidity, safety evidence.
* **Confidence (C, 0-100)** — how much the inputs can be trusted.

Routes: ``no_send`` < ``watch_candidate`` < ``promotion_review``.

Look-ahead guard: the score uses the FIRST market snapshot taken at or after the
call (``first_seen_ts``) and no later than ``max_snapshot_lag_seconds``; mention
counts only include mentions known at that moment. Scoring on "latest" data would
let the outcome leak into the feature (docs/METHODOLOGY.md, lesson #9).

The weights below are the last production version. Two historical changes are kept
as comments because the reasoning matters more than the numbers.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

RULE_VERSION = "score-v2-oss"


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return max(low, min(high, value))


def score_snapshot(snapshot: dict[str, Any], *, chain: str, chats_before: int,
                   caller_reliable: bool = False, active_chains: list[str] | None = None,
                   ) -> tuple[float, float, float, str, list[str]]:
    reasons: list[str] = []
    q = a = c = 0.0
    if active_chains is not None and chain not in active_chains:
        return 0.0, 0.0, 20.0, "no_send", ["CHAIN_NOT_IN_ACTIVE_FOCUS"]
    honeypot = snapshot.get("honeypot") or "unknown"
    if honeypot == "bad":
        return 0.0, 0.0, 90.0, "no_send", ["HONEYPOT_EVIDENCE_BAD"]
    liquidity = float(snapshot.get("liquidity_usd") or 0)
    volume = float(snapshot.get("volume_1h") or 0)
    buys = int(snapshot.get("buys_1h") or 0)
    sells = int(snapshot.get("sells_1h") or 0)
    change = float(snapshot.get("price_change_1h") or 0)

    # Liquidity bands. An earlier version showed a clean "staircase" of hopeless
    # outcomes by liquidity; it turned out liquidity had been fetched days AFTER the
    # call (both values were consequences of the same later event). On liquidity
    # taken ~5 minutes after the call the staircase disappears; only a weak edge at
    # $30k with the same sign in both halves of the period remained. The penalty for
    # very high liquidity was dropped for the same reason.
    if liquidity >= 30_000:
        q += 20
        a += 35
        reasons.append("LIQUIDITY_30K_PLUS")
    elif liquidity >= 15_000:
        q += 10
        a += 18
        reasons.append("LIQUIDITY_15K_PLUS")
    elif liquidity >= 5_000:
        q += 5
        a += 8
        reasons.append("LIQUIDITY_5K_PLUS")
    else:
        reasons.append("LIQUIDITY_SUB_5K")

    if liquidity > 0 and volume / liquidity >= 1.0:
        q += 12
        a += 8
        reasons.append("VOLUME_TO_LIQUIDITY_1X")
    elif volume > 0:
        q += 4
    if buys + sells >= 20:
        c += 8
        if buys > sells * 1.25:
            q += 8
            reasons.append("BUY_IMBALANCE")
        elif sells > buys * 1.5:
            q -= 7
            reasons.append("SELL_IMBALANCE")
    if 5 <= change <= 100:
        q += 8
        reasons.append("HEALTHY_1H_MOMENTUM")
    elif change > 150:
        q -= 5
        reasons.append("OVEREXTENDED_1H")

    if honeypot == "ok":
        a += 15
        c += 18
        reasons.append("HONEYPOT_OK_EVIDENCE")
    else:
        reasons.append("HONEYPOT_UNKNOWN")

    # A "confirmed by a second chat" bonus was removed: on three samples (and in both
    # halves of the period) it never improved outcomes, and it turned confidence into
    # a proxy for the chat count. It is still recorded as an observation.
    if chats_before >= 2:
        reasons.append("MULTI_CHAT_OBSERVED")

    if caller_reliable:
        q += 18
        c += 15
        reasons.append("CALLER_REALIZED_RELIABLE")
    else:
        reasons.append("CALLER_UNKNOWN")

    q, a, c = clamp(q), clamp(a), clamp(c + 20)
    route = "no_send"
    if q >= 45 and a >= 35 and c >= 35:
        route = "watch_candidate"
    if q >= 65 and a >= 60 and c >= 50:
        route = "promotion_review"
    return q, a, c, route, reasons


def decision_snapshot(conn: sqlite3.Connection, candidate: sqlite3.Row, max_lag: int) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT * FROM snapshots WHERE candidate_id=? AND ts>=? AND ts<=?
           ORDER BY ts, id LIMIT 1""",
        (candidate["id"], candidate["first_seen_ts"], candidate["first_seen_ts"] + max_lag),
    ).fetchone()


def score_all(conn: sqlite3.Connection, cfg: dict[str, Any], now: int | None = None) -> dict[str, int]:
    """Score every unscored candidate. A candidate without a snapshot is left unscored
    until its snapshot window (``first_seen_ts + max lag``) has passed."""
    now = int(time.time()) if now is None else now
    sc = cfg["scoring"]
    max_lag = int(sc.get("max_snapshot_lag_seconds") or 900)
    active = sc.get("active_chains")
    routes: dict[str, int] = {}
    todo = conn.execute(
        "SELECT * FROM candidates WHERE id NOT IN (SELECT candidate_id FROM scores WHERE rule_version=?)",
        (RULE_VERSION,),
    ).fetchall()
    for cand in todo:
        snap = decision_snapshot(conn, cand, max_lag)
        if snap is None and now <= cand["first_seen_ts"] + max_lag:
            routes["pending"] = routes.get("pending", 0) + 1
            continue
        if snap is None:
            q = a = 0.0
            c = 5.0
            route, reasons, decided_at, snap_id = "no_send", ["NO_TIMELY_SNAPSHOT"], cand["first_seen_ts"], None
        else:
            chats = conn.execute(
                "SELECT count(DISTINCT chat_key) FROM mentions WHERE chain=? AND ca=? AND from_bot=0 AND ts<=?",
                (cand["chain"], cand["ca"], snap["ts"]),
            ).fetchone()[0]
            q, a, c, route, reasons = score_snapshot(dict(snap), chain=cand["chain"], chats_before=chats,
                                                     active_chains=active)
            decided_at, snap_id = snap["ts"], snap["id"]
        conn.execute(
            """INSERT INTO scores(candidate_id, decided_at, snapshot_id, quality, actionability, confidence,
                   route, reasons_json, rule_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (cand["id"], decided_at, snap_id, q, a, c, route, json.dumps(reasons), RULE_VERSION),
        )
        routes[route] = routes.get(route, 0) + 1
    conn.commit()
    return routes
