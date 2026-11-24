"""One set of metrics for every result.

What is reported, and why:

* n, mean, median, share > 0 — the median is mandatory: outcomes have outliers of
  thousands of percent, some of them data glitches;
* 95 % bootstrap CI (B=2000, fixed seed) — the interval matters more than the point;
* mean without the top 1/3/5 trades — a mean held up by one token is not an edge;
* first / second half of the period — a result that does not hold in both halves
  is not a rule;
* ``lookahead_free`` — set by the caller: is the selection condition known at the
  moment of entry? ``False`` means the result is invalid by construction.

Verdict (the project's pre-registered success bar): ``alive`` only if the mean
without top-3 > 0, the lower CI bound without top-3 > 0, and both halves > 0.
"""

from __future__ import annotations

import random
import statistics as st
from typing import Any


def bootstrap_ci(values: list[float], B: int = 2000, seed: int = 1, lo: float = 0.025, hi: float = 0.975):
    if not values:
        return (float("nan"), float("nan"))
    rnd = random.Random(seed)
    n = len(values)
    means = sorted(sum(rnd.choices(values, k=n)) / n for _ in range(B))
    return means[int(lo * B)], means[int(hi * B)]


def mean_without_top(values: list[float], k: int) -> float:
    vs = sorted(values, reverse=True)
    return st.mean(vs[k:]) if len(vs) > k else float("nan")


def summarize(records: list[dict[str, Any]], label: str, lookahead_free: bool | None = None,
              B: int = 2000, seed: int = 1) -> dict[str, Any]:
    """``records``: dicts with ``r`` (fraction), ``opened_at``, optional ``censored``."""
    if not records:
        return dict(label=label, n=0, lookahead_free=lookahead_free, verdict="no_data")
    ordered = sorted(records, key=lambda x: (x["opened_at"], x["r"]))
    v = [x["r"] for x in ordered]
    lo, hi = bootstrap_ci(v, B, seed)
    h = len(ordered) // 2
    h1 = [x["r"] for x in ordered[:h]]
    h2 = [x["r"] for x in ordered[h:]]
    v3 = sorted(v, reverse=True)[3:]
    lo3, hi3 = bootstrap_ci(v3, B, seed) if v3 else (float("nan"), float("nan"))
    verdict = "insufficient"
    if len(v) > 3 and h1 and h2:
        if st.mean(h1) > 0 and st.mean(h2) > 0 and st.mean(v3) > 0 and lo3 > 0:
            verdict = "alive"
        elif st.mean(v3) <= 0 or hi3 < 0:
            verdict = "closed"
        else:
            verdict = "not_confirmed"
    if lookahead_free is False:
        verdict = "invalid_lookahead"
    return dict(
        label=label, n=len(v), mean=st.mean(v), median=st.median(v),
        share_pos=sum(1 for x in v if x > 0) / len(v), ci=(lo, hi),
        wo1=mean_without_top(v, 1), wo3=mean_without_top(v, 3), wo5=mean_without_top(v, 5),
        ci_wo3=(lo3, hi3), h1=st.mean(h1) if h1 else None, h2=st.mean(h2) if h2 else None,
        censored=sum(1 for x in records if x.get("censored")), lookahead_free=lookahead_free,
        verdict=verdict,
    )


def format_summary(s: dict[str, Any]) -> str:
    if not s.get("n"):
        return f"{s['label']}: n=0"

    def pct(x: float | None) -> str:
        return "n/a" if x is None or x != x else f"{100 * x:+.1f}%"

    return (f"{s['label']}: n={s['n']} mean={pct(s['mean'])} median={pct(s['median'])} "
            f"pos={100 * s['share_pos']:.0f}% CI[{pct(s['ci'][0])};{pct(s['ci'][1])}] "
            f"w/o top3={pct(s['wo3'])} CI_wo3[{pct(s['ci_wo3'][0])};{pct(s['ci_wo3'][1])}] "
            f"H1={pct(s['h1'])} H2={pct(s['h2'])} censored={s['censored']} "
            f"lookahead_free={s['lookahead_free']} -> {s['verdict']}")


def mean_diff_ci(a: list[float], b: list[float], B: int = 2000, seed: int = 1):
    """Difference of means (a − b) with a bootstrap CI for independent groups."""
    if not a or not b:
        return float("nan"), float("nan"), float("nan")
    rnd = random.Random(seed)
    diffs = sorted(sum(rnd.choices(a, k=len(a))) / len(a) - sum(rnd.choices(b, k=len(b))) / len(b)
                   for _ in range(B))
    return st.mean(a) - st.mean(b), diffs[int(0.025 * B)], diffs[int(0.975 * B)]
