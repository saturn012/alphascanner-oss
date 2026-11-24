#!/usr/bin/env python3
"""Generate the synthetic demo dataset in examples/ (deterministic, seed 7).

Everything is fake: chats are ``demo_chat_*``, callers are ``caller_NN``, token
addresses are zero-padded counters (``0x000...0a1``) and prices are a random walk
with fat right tails and a slight negative drift — roughly the shape of what the
project observed, so the demo output looks like the real (negative) result.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from pathlib import Path

BASE_TS = 1_700_000_000
CHAINS = ["bsc", "base", "ethereum"]


def fake_ca(i: int) -> str:
    return "0x" + f"{0xa0 + i:x}".rjust(40, "0")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="examples")
    ap.add_argument("--tokens", type=int, default=40)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(7)
    messages, snapshots, prices = [], [], []
    msg_ids: dict[str, int] = {}

    def add_msg(chat: str, ts: int, text: str, sender: str, is_bot: bool = False) -> None:
        msg_ids[chat] = msg_ids.get(chat, 0) + 1
        messages.append(dict(chat_key=chat, chat_title=chat.replace("_", " ").title(), category="demo",
                             msg_id=msg_ids[chat], ts=ts, sender_id=sender, sender_name=sender,
                             is_bot=is_bot, text=text))

    for i in range(args.tokens):
        chain = CHAINS[i % len(CHAINS)]
        ca = fake_ca(i)
        ticker = f"DEMO{i:02d}"
        ts = BASE_TS + i * 3600 + rnd.randint(0, 600)
        chat = f"demo_chat_{'abc'[i % 3]}"
        caller = f"caller_{rnd.randint(1, 8):02d}"
        mc = rnd.choice([40, 80, 120, 250, 600])
        liq = rnd.choice([3_000, 9_000, 18_000, 35_000, 60_000])
        add_msg(chat, ts, f"New call ${ticker} on {chain}\nCA: {ca}\nMC {mc}k LP {liq // 1000}k", caller)
        honeypot = rnd.choices(["ok", "unknown", "bad"], weights=[6, 3, 1])[0]
        add_msg(chat, ts + 5, f"{ticker} | {chain}\nCA: {ca}\nMC: ${mc}K | Liq: ${liq // 1000}K\n"
                f"Honeypot: {'no' if honeypot == 'ok' else 'yes' if honeypot == 'bad' else '?'}",
                "example_bot", is_bot=True)
        if rnd.random() < 0.3:
            add_msg(f"demo_chat_{'bca'[i % 3]}", ts + rnd.randint(300, 3000), f"aping {ca} again", "caller_09")
        price = mc * 1000 / 1e9
        buys, sells = rnd.randint(5, 120), rnd.randint(5, 100)
        snapshots.append(dict(chain=chain, ca=ca, ts=ts + 60, source="demo", price_usd=f"{price:.10g}",
                              liquidity_usd=liq, market_cap=mc * 1000, volume_1h=int(liq * rnd.uniform(0.2, 3)),
                              buys_1h=buys, sells_1h=sells, price_change_1h=round(rnd.uniform(-30, 160), 1),
                              honeypot=honeypot))
        # price path: 30-minute ticks for 72 h, first tick 30 s after the snapshot
        t = ts + 90
        p = price
        mu, sigma = -0.012, 0.09
        for _ in range(145):
            prices.append(dict(chain=chain, ca=ca, ts=t, price=f"{p:.10g}"))
            shock = rnd.gauss(mu, sigma)
            if rnd.random() < 0.02:
                shock += rnd.uniform(0.3, 1.2)  # rare pump
            p *= math.exp(shock)
            t += 1800
    messages.sort(key=lambda m: m["ts"])
    with open(out / "messages.jsonl", "w", encoding="utf-8") as fh:
        for m in messages:
            fh.write(json.dumps(m) + "\n")
    for name, rows in (("snapshots.csv", snapshots), ("prices.csv", prices)):
        with open(out / name, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print(f"wrote {len(messages)} messages, {len(snapshots)} snapshots, {len(prices)} ticks to {out}/")


if __name__ == "__main__":
    main()
