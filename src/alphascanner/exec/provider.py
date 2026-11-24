"""Small execution-provider contract.

Error classes encode the most important rule of live execution: when the outcome
of an order is unknown, reconcile — never resend the order blindly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Quote:
    chain: str
    token: str
    side: str
    spend_usd: float
    receive_usd: float
    fee_usd: float
    price_impact: float
    quote_id: str
    raw: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Order:
    order_id: str
    chain: str
    token: str
    intent_key: str


@dataclass(frozen=True)
class Status:
    order_id: str
    state: str
    filled_usd: float | None
    raw: dict = field(default_factory=dict)


class Provider(Protocol):
    def quote(self, chain: str, token: str, amount_usd: float, side: str = "buy") -> Quote: ...

    def buy(self, chain: str, token: str, amount_usd: float, *, intent_key: str) -> Order: ...

    def sell(self, chain: str, token: str, qty: str | None = None, *, intent_key: str,
             max_impact: float = 0.25) -> Order: ...

    def status(self, order_id: str) -> Status: ...


class ProviderError(RuntimeError):
    """Known refusal: no order was submitted."""


class ProviderGuardRefusal(ProviderError):
    """Our own pre-flight guard refused before any network call."""


class ProviderUncertain(RuntimeError):
    """The order may exist. Reconcile; never repeat the order blindly."""
