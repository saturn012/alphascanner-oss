"""Paper trader: opens virtual positions on scored candidates and steps them on ticks.

The trader is incremental: ``open_new`` opens positions for candidates scored since
the last pass, ``on_tick`` advances every open position of that token. Position
state is the same :class:`ExitState` the replay engine uses, stored as JSON, so a
paper run and a replay of the same ticks give identical numbers.

Rules that were learned the hard way and are enforced here:

* a decision needs a price no older than ``max_price_age_seconds`` (default 120 s);
  without it the entry is refused (``stale_price``), not filled at an old price;
* gas is NOT inside the per-trade return; report it on its own line;
* a control group (``control`` = every candidate with liquidity >= threshold)
  is always run next to the selected group with the same execution model.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..replay.engine import ExitState, rule_from_config
from ..replay.run import entry_tick, select_entries


class PaperTrader:
    def __init__(self, conn: sqlite3.Connection, cfg: dict[str, Any]):
        self.conn = conn
        pc = cfg["paper"]
        self.cfg = cfg
        self.run_id = pc.get("run_id") or "paper"
        self.usd = float(pc.get("usd_per_trade") or 10.0)
        self.slip = float(pc.get("entry_slippage") or 1.028)
        self.max_age = int(pc.get("max_price_age_seconds") or 120)
        self.rule = rule_from_config(pc["rule"])

    def open_new(self) -> dict[str, int]:
        opened = refused = 0
        for grp, entries in select_entries(self.conn, self.cfg).items():
            for e in entries:
                exists = self.conn.execute(
                    "SELECT 1 FROM paper_positions WHERE run_id=? AND grp=? AND candidate_id=?",
                    (self.run_id, grp, e["candidate_id"])).fetchone()
                if exists:
                    continue
                tick = entry_tick(self.conn, e["chain"], e["ca"], e["decided_at"], self.max_age)
                if tick is None:
                    refused += 1  # stale_price: no fresh price at decision time
                    continue
                pin = tick["price"] * self.slip
                state = ExitState.at_entry(pin, self.rule, tick["ts"], tick["price"])
                sell = "honeypot" if e["honeypot"] == "bad" else "unknown"
                self.conn.execute(
                    """INSERT INTO paper_positions(run_id, grp, candidate_id, chain, ca, signal_ts, opened_at,
                           entry_price, usd_in, sellability, state_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (self.run_id, grp, e["candidate_id"], e["chain"], e["ca"], e["decided_at"], tick["ts"],
                     pin, self.usd, sell, json.dumps(state.to_dict())))
                if sell == "honeypot":  # unsellable: -100 % at once, as in replay
                    pid = self.conn.execute("SELECT last_insert_rowid()").fetchone()[0]
                    self._close(pid, state, tick["ts"], "honeypot", -1.0)
                opened += 1
        self.conn.commit()
        return {"opened": opened, "refused_stale_price": refused}

    def on_tick(self, chain: str, ca: str, ts: int, price: float) -> int:
        closed = 0
        rows = self.conn.execute(
            "SELECT * FROM paper_positions WHERE run_id=? AND chain=? AND ca=? AND status='open' AND opened_at<?",
            (self.run_id, chain, ca, ts)).fetchall()
        for row in rows:
            state = ExitState.from_dict(json.loads(row["state_json"]))
            if row["sellability"] == "honeypot":
                self._close(row["id"], state, ts, "honeypot", -1.0)
                closed += 1
                continue
            if state.step(ts, price):
                state.finish()
                self._close(row["id"], state, state.exit_ts or ts, state.status, state.r)
                closed += 1
            else:
                self.conn.execute("UPDATE paper_positions SET state_json=? WHERE id=?",
                                  (json.dumps(state.to_dict()), row["id"]))
        return closed

    def _close(self, pid: int, state: ExitState, at: int, reason: str | None, r: float | None) -> None:
        self.conn.execute(
            """UPDATE paper_positions SET state_json=?, status='closed', closed_at=?, exit_reason=?, r=?
               WHERE id=?""", (json.dumps(state.to_dict()), at, reason, r, pid))

    def close_all(self, reason: str = "end") -> int:
        """End of observation: mark remaining positions to the last price (censored)."""
        rows = self.conn.execute("SELECT * FROM paper_positions WHERE run_id=? AND status='open'",
                                 (self.run_id,)).fetchall()
        for row in rows:
            state = ExitState.from_dict(json.loads(row["state_json"]))
            if row["sellability"] == "honeypot":
                self._close(row["id"], state, row["opened_at"], "honeypot", -1.0)
                continue
            if state.last is None:
                state.last = row["entry_price"] / self.slip
            state.finish()
            self._close(row["id"], state, state.last_ts or row["opened_at"], reason, state.r)
        self.conn.commit()
        return len(rows)

    def run_over_stored_ticks(self) -> dict[str, int]:
        """Feed every stored tick in time order (offline paper run on recorded prices)."""
        stats = self.open_new()
        closed = 0
        tokens = self.conn.execute(
            "SELECT DISTINCT chain, ca FROM paper_positions WHERE run_id=? AND status='open'",
            (self.run_id,)).fetchall()
        for t in tokens:
            for tick in self.conn.execute(
                    "SELECT ts, price FROM prices WHERE chain=? AND ca=? ORDER BY ts", (t["chain"], t["ca"])
            ).fetchall():
                closed += self.on_tick(t["chain"], t["ca"], tick["ts"], tick["price"])
        self.conn.commit()
        stats["closed"] = closed
        stats["censored"] = self.close_all()
        return stats

    def summary(self) -> dict[str, Any]:
        from ..replay.metrics import summarize

        out = {}
        for grp in ("selected", "control"):
            rows = self.conn.execute(
                "SELECT r, opened_at, exit_reason FROM paper_positions WHERE run_id=? AND grp=? AND status='closed'",
                (self.run_id, grp)).fetchall()
            recs = [dict(r=x["r"], opened_at=x["opened_at"], censored=x["exit_reason"] == "end") for x in rows
                    if x["r"] is not None]
            s = summarize(recs, f"paper/{grp}", lookahead_free=True)
            s["usd_in"] = self.usd * len(recs)
            s["usd_pnl"] = sum(self.usd * x["r"] for x in recs)
            out[grp] = s
        return out
