"""One honest trade-outcome engine over an observed price path.

Why one engine: during the project the key numbers were computed by different
scripts with different bugs. Every parameter here guards against a specific
mistake (numbers refer to docs/METHODOLOGY.md, "Lessons"):

* entry anchor (#1) — the caller passes the first price observed NOT BEFORE the
  signal; the engine never looks back;
* payout hard-coded as a number (#2) — levels are derived from rule parameters;
* different rules in compared models (#3) — one ``ExitState`` for paper AND replay;
* stop fill better than the stop (#33) — stops pay ``min(level, tick) * exit_mult``;
* sellability (honeypot) — a token that cannot be sold is −100 %, not a "10x".

Within one observation the stop is checked before targets (conservative). If the
path ends before an exit, the outcome is ``censored`` at the last observed price
(never silently dropped).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

STATUS_STOP = "stop"
STATUS_TARGET = "target"
STATUS_TRAIL = "trail"
STATUS_END = "end"
STATUS_HONEYPOT = "honeypot"


def clean_bad_ticks(path: list[tuple[int, float]], jump: float = 10.0, revert: float = 10.0):
    """Remove isolated glitch ticks: a jump >= ``jump`` that reverts within 1-2 ticks.

    Only point glitches are removed; filtering "by jump size" alone would also
    delete genuine multi-x moves. Returns ``(clean_path, n_removed)``.
    """
    n = len(path)
    bad: set[int] = set()
    for i in range(n - 1):
        pi, pj = path[i][1], path[i + 1][1]
        if pi <= 0 or pj <= 0:
            continue
        r = pj / pi
        nxt = [path[k][1] for k in range(i + 2, min(i + 4, n))]
        if r >= jump and nxt and min(nxt) <= pj / revert:
            bad.add(i + 1)
        elif r <= 1.0 / jump and nxt and max(nxt) >= pj * revert:
            bad.add(i + 1)
    return [path[i] for i in range(n) if i not in bad], len(bad)


@dataclass
class ExitState:
    """Incremental exit state of one position (serializable to JSON).

    ``rule`` keys: ``timeout`` (s, required), ``stop`` (multiple or None),
    ``targets`` [[multiple, share], ...], ``trail_from_peak`` (fraction or None),
    ``trail_after_targets`` (bool), ``trail_activate_multi`` (multiple or None),
    ``exit_mult`` (default 0.97), ``fill`` ('tick' | 'level' | 'tick_live').
    """

    pin: float
    rule: dict[str, Any]
    t0: int | None = None
    peak: float = 0.0
    prev: float | None = None
    last: float | None = None
    last_ts: int | None = None
    cash: float = 0.0
    remain: float = 1.0
    tgt_i: int = 0
    done: bool = False
    status: str | None = None
    exit_ts: int | None = None
    exits: list = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.peak:
            self.peak = self.pin

    def _sell(self, level: float, tick: float) -> float:
        fill = self.rule.get("fill", "tick")
        if fill == "level":
            return level
        if fill == "tick_live":
            # targets pay the observed tick; the level only on a >=2x single-step jump
            # (suspected fake print on a bonding curve)
            if self.prev is not None and self.prev > 0 and tick >= 2.0 * self.prev:
                return level
            return tick
        return min(level, tick)

    def _close(self, status: str, at: int) -> None:
        self.done, self.status, self.exit_ts = True, status, at

    def step(self, at: int, p: float) -> bool:
        """Feed one observation. Returns True when the position is fully closed."""
        if self.done:
            return True
        if self.t0 is None:
            self.t0 = at
        if at - self.t0 > self.rule["timeout"]:
            self.finish()
            return True
        r = self.rule
        em = r.get("exit_mult", 0.97)
        self.prev, self.last, self.last_ts = self.last, p, at
        self.peak = max(self.peak, p)
        stop = r.get("stop")
        if stop is not None and self.remain > 0 and p <= stop * self.pin:
            self.cash += self.remain * self._sell(stop * self.pin, p) * em
            self.remain = 0.0
            self.exits.append(("stop", at, p))
            self._close(STATUS_STOP, at)
            return True
        targets = r.get("targets") or []
        while self.tgt_i < len(targets):
            mult, share = targets[self.tgt_i]
            if p >= mult * self.pin and self.remain > 0:
                s = min(share, self.remain)
                self.cash += s * self._sell(mult * self.pin, p) * em
                self.remain -= s
                self.exits.append((f"target{mult:g}", at, p))
                self.tgt_i += 1
            else:
                break
        if self.remain <= 1e-9:
            self._close(STATUS_TARGET, at)
            return True
        trail = r.get("trail_from_peak")
        if trail is not None and self.remain > 0:
            act = r.get("trail_activate_multi")
            armed = act is None or self.peak >= act * self.pin
            if r.get("trail_after_targets") and self.tgt_i < len(targets):
                armed = False
            if armed:
                lvl = self.peak * (1 - trail)
                if p <= lvl:
                    self.cash += self.remain * self._sell(lvl, p) * em
                    self.remain = 0.0
                    self.exits.append(("trail", at, p))
                    self._close(STATUS_TRAIL, at)
                    return True
        return False

    def finish(self) -> None:
        """End of observation without an exit: mark to the last price (censored)."""
        if self.done:
            return
        if self.last is not None:
            self.cash += self.remain * self.last * self.rule.get("exit_mult", 0.97)
            self.remain = 0.0
        self.done, self.status = True, STATUS_END

    @property
    def r(self) -> float | None:
        if self.last is None:
            return None
        return self.cash / self.pin - 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ExitState:
        return cls(**d)

    @classmethod
    def at_entry(cls, pin: float, rule: dict[str, Any], ts: int, price: float) -> ExitState:
        """State opened on the entry tick: the timeout counts from ``ts`` and a position
        with no usable later tick is marked to the entry price."""
        return cls(pin=pin, rule=rule, t0=ts, peak=price, last=price, last_ts=ts)


def simulate(pin: float, path: list[tuple[int, float]], rule: dict[str, Any],
             sellability: str | None = None,
             entry: tuple[int, float] | None = None) -> dict[str, Any] | None:
    """Outcome of one trade. ``pin`` already includes entry slippage.

    Returns ``dict(r, status, censored, exit_ts, exits)``; ``r`` is a fraction
    (0.15 = +15 %). ``None`` if the path is empty. ``entry`` is the raw entry tick
    ``(ts, price)``; the timeout counts from it (default: the first observation).
    """
    if sellability == "honeypot":
        return dict(r=-1.0, status=STATUS_HONEYPOT, censored=False, exit_ts=None, exits=[])
    if not path:
        return None
    st = ExitState.at_entry(pin, rule, *entry) if entry else ExitState(pin=pin, rule=rule)
    for at, p in path:
        if st.step(at, p):
            break
    st.finish()
    return dict(r=st.r, status=st.status, censored=st.status == STATUS_END,
                exit_ts=st.exit_ts, exits=st.exits)


# ---------- named rules used in the project's reports ----------

def rule_fixed_target(target: float = 1.35, share: float = 0.9, stop: float = 0.4,
                      timeout: int = 6 * 3600, fill: str = "tick_live") -> dict[str, Any]:
    """The live bot's rule: sell 90 % at x1.35, stop at x0.4, 6 h timeout."""
    return dict(timeout=timeout, stop=stop, targets=[[target, share]], exit_mult=0.97, fill=fill)


def rule_trail(activate: float = 1.5, trail: float = 0.2, stop: float = 0.6,
               timeout: int = 72 * 3600, fill: str = "tick_live") -> dict[str, Any]:
    """Trailing 20 % from the peak once the price reached x1.5."""
    return dict(timeout=timeout, stop=stop, targets=[], trail_from_peak=trail,
                trail_activate_multi=activate, exit_mult=0.97, fill=fill)


def rule_body2(stop: float = 0.6, timeout: int = 72 * 3600, share: float = 0.5, trail: float = 0.3,
               fill: str = "tick_live") -> dict[str, Any]:
    """Sell ``share`` at x2, trail the rest by ``trail``."""
    return dict(timeout=timeout, stop=stop, targets=[[2.0, share]], trail_from_peak=trail,
                trail_after_targets=True, exit_mult=0.97, fill=fill)


def rule_ladder(stop: float = 0.6, timeout: int = 7 * 24 * 3600, fill: str = "tick_live") -> dict[str, Any]:
    """x2: 40 %, x4: 20 %, x8: 20 %, the rest is held to the timeout."""
    return dict(timeout=timeout, stop=stop, targets=[[2.0, 0.4], [4.0, 0.2], [8.0, 0.2]],
                exit_mult=0.97, fill=fill)


def rule_from_config(spec: dict[str, Any]) -> dict[str, Any]:
    spec = dict(spec)
    name = spec.pop("name", "trail")
    if "timeout_hours" in spec:
        spec["timeout"] = int(float(spec.pop("timeout_hours")) * 3600)
    builders = {"trail": rule_trail, "fixed_target": rule_fixed_target, "body2": rule_body2,
                "ladder": rule_ladder}
    if name not in builders:
        raise ValueError(f"unknown rule {name!r}; known: {sorted(builders)}")
    return builders[name](**spec)
