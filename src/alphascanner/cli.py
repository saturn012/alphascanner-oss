"""Command-line entry point: ``python -m alphascanner <command>``."""

from __future__ import annotations

import argparse
import csv
import json
import sys

from . import config as config_mod
from .db import connect
from .parser.calls import normalize_ca


def _import_snapshots(conn, path: str) -> int:
    n = 0
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            cand = conn.execute("SELECT id FROM candidates WHERE chain=? AND ca=?",
                                (row["chain"].lower(), normalize_ca(row["ca"]))).fetchone()
            if not cand:
                continue
            conn.execute(
                """INSERT INTO snapshots(candidate_id, ts, source, price_usd, liquidity_usd, market_cap,
                       volume_1h, buys_1h, sells_1h, price_change_1h, honeypot)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (cand["id"], int(row["ts"]), row.get("source") or "csv", float(row["price_usd"]),
                 float(row["liquidity_usd"]), float(row["market_cap"]), float(row["volume_1h"]),
                 int(row["buys_1h"]), int(row["sells_1h"]), float(row["price_change_1h"]),
                 row.get("honeypot") or "unknown"))
            n += 1
    conn.commit()
    return n


def _import_prices(conn, path: str) -> int:
    with open(path, encoding="utf-8") as fh:
        rows = [(r["chain"].lower(), normalize_ca(r["ca"]), int(r["ts"]), float(r["price"]))
                for r in csv.DictReader(fh)]
    rows = [r for r in rows if r[3] > 0]  # a non-positive price is a feed error, never a tick
    conn.executemany("INSERT OR IGNORE INTO prices(chain, ca, ts, price) VALUES (?, ?, ?, ?)", rows)
    conn.commit()
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="alphascanner", description=__doc__)
    ap.add_argument("--config", help="path to config JSON (see configs/*.example.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="interactive Telegram login (creates the session file)")
    sub.add_parser("collect", help="one Telegram collection pass over configured sources")
    p = sub.add_parser("import-messages", help="import messages from JSONL")
    p.add_argument("path")
    p = sub.add_parser("import-snapshots", help="import market snapshots from CSV")
    p.add_argument("path")
    p = sub.add_parser("import-prices", help="import price ticks from CSV (chain,ca,ts,price)")
    p.add_argument("path")
    sub.add_parser("parse", help="extract mentions and candidates from new messages")
    sub.add_parser("score", help="score candidates on their first timely snapshot")
    sub.add_parser("paper", help="offline paper run over stored ticks, then summary")
    sub.add_parser("replay", help="batch replay of selected vs control with the same engine")
    args = ap.parse_args(argv)

    cfg = config_mod.load(args.config)
    if args.cmd == "login":
        from .collector.telegram import run_login
        run_login(cfg)
        return 0
    conn = connect(cfg["database"])
    if args.cmd == "collect":
        from .collector.telegram import run_collect
        result = run_collect(cfg, conn)
    elif args.cmd == "import-messages":
        from .collector.jsonl import import_jsonl
        result = import_jsonl(conn, args.path)
    elif args.cmd == "import-snapshots":
        result = {"snapshots": _import_snapshots(conn, args.path)}
    elif args.cmd == "import-prices":
        result = {"prices": _import_prices(conn, args.path)}
    elif args.cmd == "parse":
        from .parser.ledger import parse_new_messages
        result = parse_new_messages(conn, cfg["parser"].get("default_chain"))
    elif args.cmd == "score":
        from .scoring.score import score_all
        result = {"routes": score_all(conn, cfg)}
    elif args.cmd == "paper":
        from .paper.trader import PaperTrader
        from .replay.metrics import format_summary
        trader = PaperTrader(conn, cfg)
        stats = trader.run_over_stored_ticks()
        summ = trader.summary()
        for s in summ.values():
            print(format_summary(s))
            if s.get("n"):
                print(f"    money: ${s['usd_pnl']:+.2f} on ${s['usd_in']:.2f} invested (gas not included)")
        result = {"stats": stats}
    elif args.cmd == "replay":
        from .replay.metrics import format_summary
        from .replay.run import replay
        out = replay(conn, cfg)
        for s in out["groups"].values():
            print(format_summary(s) + f" no_fresh_price={s['no_fresh_price']}")
        if "selected_minus_control" in out:
            d, lo, hi = out["selected_minus_control"]
            print(f"selected - control: {100 * d:+.1f} pp CI[{100 * lo:+.1f};{100 * hi:+.1f}]")
        result = {"rule": out["rule"]}
    else:  # pragma: no cover
        ap.error(f"unknown command {args.cmd}")
        return 2
    print(json.dumps(result, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
