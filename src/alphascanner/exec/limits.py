"""Hard execution limits and a file-based kill switch (fail-closed).

Two stop modes are written into the kill-switch file header:
``AUTO_ENTRY_ONLY`` (set by automatic guards) blocks new entries but lets exits
run; ``MANUAL_FULL_STOP`` (set by the operator) blocks everything.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

AUTO_ENTRY_ONLY = "AUTO_ENTRY_ONLY"
MANUAL_FULL_STOP = "MANUAL_FULL_STOP"


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reason: str


@dataclass(frozen=True)
class Limits:
    kill_switch: Path
    min_position_usd: float = 2.0
    max_position_usd: float = 5.0
    max_daily_usd: float = 50.0
    max_open_positions: int = 5
    max_price_impact: float = 0.05

    @classmethod
    def from_config(cls, ec: dict[str, Any]) -> Limits:
        return cls(kill_switch=Path(ec.get("kill_switch_path") or "data/EXEC_STOP"),
                   min_position_usd=float(ec.get("min_position_usd", 2.0)),
                   max_position_usd=float(ec.get("max_position_usd", 5.0)),
                   max_daily_usd=float(ec.get("max_daily_usd", 50.0)),
                   max_open_positions=int(ec.get("max_open_positions", 5)),
                   max_price_impact=float(ec.get("max_price_impact", 0.05)))

    def stop_mode(self) -> str | None:
        if not self.kill_switch.exists():
            return None
        try:
            first = (self.kill_switch.read_text(encoding="utf-8").splitlines() or [""])[0].strip()
        except (OSError, UnicodeError):
            return "manual"
        return "auto" if first == AUTO_ENTRY_ONLY else "manual"

    def check_buy(self, *, amount_usd: float, price_impact: float, spent_today_usd: float,
                  open_positions: int) -> Verdict:
        mode = self.stop_mode()
        if mode:
            return Verdict(False, f"kill switch engaged ({mode}) at {self.kill_switch}")
        if amount_usd < self.min_position_usd:
            return Verdict(False, f"position ${amount_usd:.2f} below minimum ${self.min_position_usd:.2f}")
        if amount_usd > self.max_position_usd:
            return Verdict(False, f"position ${amount_usd:.2f} above cap ${self.max_position_usd:.2f}")
        if spent_today_usd + amount_usd > self.max_daily_usd:
            return Verdict(False, f"daily cap ${self.max_daily_usd:.0f} reached (spent ${spent_today_usd:.2f})")
        if open_positions >= self.max_open_positions:
            return Verdict(False, f"{open_positions} positions open, cap {self.max_open_positions}")
        if price_impact > self.max_price_impact:
            return Verdict(False, f"price impact {100 * price_impact:.1f}% above {100 * self.max_price_impact:.0f}%")
        return Verdict(True, "ok")

    def check_sell(self) -> Verdict:
        return Verdict(False, "manual full stop engaged") if self.stop_mode() == "manual" else Verdict(True, "ok")

    def engage(self, reason: str, *, manual: bool = False) -> None:
        self.kill_switch.parent.mkdir(parents=True, exist_ok=True)
        header = MANUAL_FULL_STOP if manual else AUTO_ENTRY_ONLY
        self.kill_switch.write_text(f"{header}\n{time.strftime('%Y-%m-%d %H:%M:%S')} {reason}\n", encoding="utf-8")

    def release(self) -> None:
        self.kill_switch.unlink(missing_ok=True)
