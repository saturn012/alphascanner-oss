"""Dry-run provider: deterministic fake quotes and orders, no network."""

from __future__ import annotations

import hashlib

from .provider import Order, Quote, Status


class DryRunProvider:
    def __init__(self, fee_rate: float = 0.01, impact: float = 0.01):
        self.fee_rate = fee_rate
        self.impact = impact
        self.orders: dict[str, Order] = {}

    def quote(self, chain: str, token: str, amount_usd: float, side: str = "buy") -> Quote:
        fee = amount_usd * self.fee_rate
        return Quote(chain, token, side, amount_usd, amount_usd - fee, fee, self.impact, f"dry-{side}")

    def _order(self, chain: str, token: str, intent_key: str) -> Order:
        oid = "dry-" + hashlib.sha256(intent_key.encode()).hexdigest()[:12]
        # idempotent by intent key: the same intent never creates a second order
        return self.orders.setdefault(intent_key, Order(oid, chain, token, intent_key))

    def buy(self, chain: str, token: str, amount_usd: float, *, intent_key: str) -> Order:
        return self._order(chain, token, intent_key)

    def sell(self, chain: str, token: str, qty: str | None = None, *, intent_key: str,
             max_impact: float = 0.25) -> Order:
        return self._order(chain, token, intent_key)

    def status(self, order_id: str) -> Status:
        return Status(order_id, "filled", None)
