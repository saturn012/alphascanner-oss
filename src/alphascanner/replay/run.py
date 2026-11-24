"""Batch replay over a frozen database: the same entries and exits as paper.

For each candidate group (``selected`` = routed by the scorer, ``control`` = every
candidate with enough liquidity at the call), entry is the first tick with
``ts >= decision time`` within ``max_price_age_seconds``, times the entry slippage.
Exits use :class:`alphascanner.replay.engine.ExitState`, exactly like paper.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .engine import rule_from_config, simulate
from .metrics import mean_diff_ci, summarize


def select_entries(conn: sqlite3.Connection, cfg: dict[str, Any]) -> dict[str, list[sqlite3.Row]]:
    pc = cfg["paper"]
    routes = tuple(pc.get("routes") or ["watch_candidate", "promotion_review"])
    rows = conn.execute(
        """SELECT c.id AS candidate_id, c.chain, c.ca, s.decided_at, s.route, sn.liquidity_usd, sn.honeypot
           FROM candidates c JOIN scores s ON s.candidate_id=c.id
           LEFT JOIN snapshots sn ON sn.id=s.snapshot_id
           WHERE s.id = (SELECT max(id) FROM scores WHERE candidate_id=c.id)"""
    ).fetchall()
    min_liq = float(pc.get("control_min_liquidity_usd") or 0)
    return {
        "selected": [r for r in rows if r["route"] in routes],
        "control": [r for r in rows if r["liquidity_usd"] is not None and r["liquidity_usd"] >= min_liq],
    }


def entry_tick(conn: sqlite3.Connection, chain: str, ca: str, at: int, max_age: int):
    return conn.execute(
        "SELECT ts, price FROM prices WHERE chain=? AND ca=? AND ts>=? AND ts<=? AND price>0 ORDER BY ts LIMIT 1",
        (chain, ca, at, at + max_age),
    ).fetchone()


def replay(conn: sqlite3.Connection, cfg: dict[str, Any]) -> dict[str, Any]:
    pc = cfg["paper"]
    rule = rule_from_config(pc["rule"])
    slip = float(pc.get("entry_slippage") or 1.028)
    max_age = int(pc.get("max_price_age_seconds") or 120)
    out: dict[str, Any] = {"rule": rule, "groups": {}}
    results: dict[str, list[float]] = {}
    for grp, entries in select_entries(conn, cfg).items():
        records = []
        no_fresh = 0
        for e in entries:
            tick = entry_tick(conn, e["chain"], e["ca"], e["decided_at"], max_age)
            if tick is None:
                no_fresh += 1
                continue
            path = [(r["ts"], r["price"]) for r in conn.execute(
                "SELECT ts, price FROM prices WHERE chain=? AND ca=? AND ts>? ORDER BY ts",
                (e["chain"], e["ca"], tick["ts"]))]
            sell = "honeypot" if e["honeypot"] == "bad" else None
            res = simulate(tick["price"] * slip, path or [(tick["ts"], tick["price"])], rule, sell,
                           entry=(tick["ts"], tick["price"]))
            if res is None:
                continue
            records.append(dict(r=res["r"], opened_at=tick["ts"], censored=res["censored"]))
        s = summarize(records, grp, lookahead_free=True)
        s["no_fresh_price"] = no_fresh
        out["groups"][grp] = s
        results[grp] = [x["r"] for x in records]
    if results.get("selected") and results.get("control"):
        out["selected_minus_control"] = mean_diff_ci(results["selected"], results["control"])
    return out
