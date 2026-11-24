"""Market snapshots from the public DexScreener API (no key required).

Used in live paper mode to store a snapshot right after a call and price ticks
for open positions. Respect the provider's rate limits; the demo never calls it.
"""

from __future__ import annotations

import json
import time
import urllib.request
from typing import Any

API = "https://api.dexscreener.com/latest/dex/tokens/{ca}"
CHAIN_IDS = {"bsc": "bsc", "base": "base", "ethereum": "ethereum", "solana": "solana", "arbitrum": "arbitrum"}


def fetch_pairs(ca: str, timeout: float = 10.0) -> list[dict[str, Any]]:
    req = urllib.request.Request(API.format(ca=ca), headers={"User-Agent": "alphascanner-oss"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp)
    return list(data.get("pairs") or [])


def best_pair(pairs: list[dict[str, Any]], chain: str) -> dict[str, Any] | None:
    """Most liquid pair on the chain. Pin the pair to the position at entry:
    switching pairs later mixes prices that can differ by multiples."""
    chain_id = CHAIN_IDS.get(chain, chain)
    same = [p for p in pairs if p.get("chainId") == chain_id]
    return max(same, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0), default=None)


def snapshot_from_pair(pair: dict[str, Any]) -> dict[str, Any]:
    txns = (pair.get("txns") or {}).get("h1") or {}
    return {
        "ts": int(time.time()),
        "source": "dexscreener",
        "price_usd": float(pair.get("priceUsd") or 0) or None,
        "liquidity_usd": (pair.get("liquidity") or {}).get("usd"),
        "market_cap": pair.get("marketCap") or pair.get("fdv"),
        "volume_1h": (pair.get("volume") or {}).get("h1"),
        "buys_1h": txns.get("buys"),
        "sells_1h": txns.get("sells"),
        "price_change_1h": (pair.get("priceChange") or {}).get("h1"),
        "pair_address": pair.get("pairAddress"),
    }
