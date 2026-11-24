"""Deterministic extraction of token calls from message text.

A "call" here is any message that contains a contract address (CA). The parser
does not judge quality; it only extracts identity and the numbers that bot cards
usually print (market cap, liquidity, taxes, honeypot verdict).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

RE_EVM = re.compile(r"(?<![a-fA-F0-9x])0x[a-fA-F0-9]{40}(?![a-fA-F0-9])")
# Solana mints are 32-44 base58 chars; require at least one digit and one letter
# to avoid matching plain words.
RE_SOL = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
RE_TICKER = re.compile(r"\$([A-Za-z][A-Za-z0-9_]{1,15})\b")
_NUM = r"\$?([0-9][0-9,._]*\s*[KMBkmb]?)"
RE_MCAP = re.compile(r"\b(?:mcap|mc|market\s*cap|marketcap)\s*[:=\- `]*" + _NUM, re.I)
RE_FDV = re.compile(r"\bFDV\s*[:=\- `]*" + _NUM, re.I)
RE_LIQ = re.compile(r"\b(?:liquidity|liq|lp)\s*[:=\- `]*" + _NUM, re.I)
RE_TAX = re.compile(r"\btax\s*[:=]\s*`?([0-9.]+)\s*/\s*([0-9.]+)`?", re.I)

CHAIN_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("base", (" base ", "basescan", "#base")),
    ("ethereum", ("ethereum", "etherscan", " eth ", "#eth")),
    ("bsc", (" bsc ", "bscscan", "bnb chain", "#bsc", "four.meme")),
    ("arbitrum", ("arbitrum", "arbiscan")),
    ("solana", ("solana", "solscan", " sol ", "pump.fun", "#sol")),
)


def normalize_ca(value: str) -> str:
    """Lower-case EVM addresses; keep base58 (Solana) case — it is case-sensitive."""
    raw = str(value or "").strip()
    return raw.lower() if raw.lower().startswith("0x") else raw


def parse_num(raw: Any) -> float | None:
    if raw is None:
        return None
    value = str(raw).replace(",", "").replace("_", "").replace("$", "").strip()
    if not value:
        return None
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get(value[-1:].upper(), 1.0)
    if mult != 1.0:
        value = value[:-1]
    try:
        return float(value.strip()) * mult
    except ValueError:
        return None


def _hint_re(hints: tuple[str, ...]) -> re.Pattern[str]:
    parts = [r"\b" + re.escape(h.strip()) + r"\b" if h != h.strip() else re.escape(h) for h in hints]
    return re.compile("|".join(parts))


_CHAIN_RES = [(chain, _hint_re(hints)) for chain, hints in CHAIN_HINTS]


def infer_chain(text: str) -> str | None:
    low = str(text or "").lower()
    for chain, rx in _CHAIN_RES:
        if rx.search(low):
            return chain
    return None


def parse_honeypot(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"(?:honeypot|\bhp\b)\s*[:=]?\s*(?:❌|yes|true|bad|unsafe)", low):
        return "bad"
    if "not a honeypot" in low or re.search(r"(?:honeypot|\bhp\b)\s*[:=]?\s*(?:✅|no|false|safe|ok)", low):
        return "ok"
    return "unknown"


def _looks_like_solana(token: str) -> bool:
    return any(c.isdigit() for c in token) and any(c.isalpha() for c in token)


@dataclass
class Call:
    chain: str
    ca: str
    ticker: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)


def extract_calls(text: str, default_chain: str | None = None) -> list[Call]:
    """All distinct CAs in a message, with the chain inferred from the text.

    EVM addresses without a chain hint get ``default_chain`` or ``"evm"``
    (unresolved). A ``0x`` + 64-hex string is NOT treated as a token: it is
    usually a pool id or a transaction hash.
    """
    text = text or ""
    chain_hint = infer_chain(text)
    tickers = RE_TICKER.findall(text)
    ticker = tickers[0].upper() if tickers else None
    seen: set[str] = set()
    calls: list[Call] = []
    for raw in RE_EVM.findall(text):
        ca = normalize_ca(raw)
        if ca in seen:
            continue
        seen.add(ca)
        chain = chain_hint if chain_hint and chain_hint != "solana" else (default_chain or "evm").lower()
        calls.append(Call(chain=chain, ca=ca, ticker=ticker))
    stripped = RE_EVM.sub(" ", re.sub(r"0x[a-fA-F0-9]{41,}", " ", text))
    for raw in RE_SOL.findall(stripped):
        if not _looks_like_solana(raw) or raw in seen:
            continue
        seen.add(raw)
        calls.append(Call(chain="solana", ca=raw, ticker=ticker))
    return calls


def parse_bot_card(text: str) -> dict[str, Any]:
    """Numbers a typical bot card prints. Missing values stay ``None``."""
    text = text or ""
    mcap = RE_MCAP.search(text)
    fdv = RE_FDV.search(text)
    liq = RE_LIQ.search(text)
    tax = RE_TAX.search(text)
    market_cap = parse_num(mcap.group(1)) if mcap else None
    fdv_v = parse_num(fdv.group(1)) if fdv else None
    return {
        "market_cap": market_cap if market_cap is not None else fdv_v,
        "fdv": fdv_v,
        "liquidity_usd": parse_num(liq.group(1)) if liq else None,
        "honeypot": parse_honeypot(text),
        "buy_tax": float(tax.group(1)) if tax else None,
        "sell_tax": float(tax.group(2)) if tax else None,
    }
