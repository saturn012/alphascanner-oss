# Results: no edge found

About five and a half months (June to December 2026) of collection, paper trading
and replay on EVM (mostly BSC and Base) memecoin calls from Telegram chats. The
project was frozen on 2026-12-01 (see [Why it stopped](#why-it-stopped)). Source
chats are not named here on purpose. Numbers come from the project's conclusions
registry of pre-registered tests and from the decision log.

> Not financial advice. These are paper results with realistic fills; real trading
> would add fees, failed transactions and worse slippage.

## Summary

| Test | Population | Result | Verdict |
|---|---|---|---|
| LLM paper fund: forward paper fund run by an LLM agent (DeepSeek model), 4-day window | 41 positions | $1000 → $633 (**−36.7 %**); 22 % winners; median x0.50; halves −27 % / −50 % | closed |
| LLM paper fund baselines: same window, same simulator | all calls with liquidity >= $8K (n=725); rule mechanics (n=262); a signal bot (n=21) | −29.7 %; −36.5 %; −27 % | no baseline is positive |
| Strategy-profile paper run: 10-day window, 20 profiles | 2 134 closed trades | median per trade negative for **all 20** profiles; overall median −15.2 %, mean −1.07 % | closed |
| Tick replay of exit rules | frozen snapshot | every tested rule negative, e.g. trail 20 % after x1.5: −17.5 % (CI [−28.4; −6.0]), n=82 | closed |
| Holdout test of the only positive slice | 597 untouched positions | 5 %-trimmed mean −13.8 % … −16.6 % (CIs below zero) in all four scenarios | closed |
| Two-chat confirmation signal | n=597 | +15.9 % vs −9.6 % was look-ahead; honest entry: mean without top-3 −6.8 % (CI [−10.0; −3.7]) | retracted |
| Large-cap tokens ($1–50M), ladder x2/x5/x10, stop x0.5, trail 30 % | n=531; held-out last third n=177 | −9.7 % (CI [−14.2; −5.3]); held-out −8.5 % (CI [−16.3; −0.1]) | closed |
| Copying wallets that "caught" multiples | wallet skill vs copy outcome | skill weakly present (Spearman 0.33), but copying with a 30–120 s delay gives a median multiple ≤ 1 | closed |
| Cross-exchange funding-rate spread (side study) | 13-week frozen window | gross +7.5 %/yr on notional; on capital −7.2 %/yr (market orders) or +1.3 … +1.8 %/yr (maker), CIs include zero | bar not met |
| Last forward paper run before the freeze | 4 weeks | −8.85 %; without top-3 −11.24 % | stopped |

## Details

**LLM paper fund.** An agent (DeepSeek model) picked positions from the live call stream with a
$1000 virtual capital over four days. End capital $633 (−36.7 %), or $529 (−47 %) if
the three positions still open at the end are counted as zero. 41 positions, 22 %
profitable, median outcome x0.50; without the top-3 trades −$544 on $1250 invested;
both halves negative. Against equal execution the fund's selection ranked in the 10th
percentile versus "all calls with liquidity >= $8K" and the 26th versus the rule
mechanics. The success bar fixed before the result (>= 95th percentile, capital
>= $1000, mean without top-3 > 0) failed on every point.

**Strategy-profile paper run.** 2 134 closed trades across 20 profiles. The median trade was
negative for every profile. The window total looked only slightly negative because of
one token that returned +2939 % … +4218 % in three profiles (+$1015.8 combined at $10
per entry). Without that one token the window is −$1245.1 instead of −$229.3, and
profile means range from −17.3 % to +0.5 %.

**Tick replay of exit rules.** Exit rules that looked positive on candles were replayed
on minute ticks with costs inside (entry x1.028, exit `min(level, tick) × 0.97`). All
of them turned negative; the only positive slice (+16.3 %, n=617, CI touching zero)
was sent to a holdout.

**Holdout test.** That slice was tested on 597 positions nobody had looked at, with
a pre-registered rule and no parameter grid. Means were slightly positive in some
scenarios (+1.1 % … +11.4 %) but were carried by a few tokens: the 5 %-trimmed mean
was −13.8 % to −16.6 % with confidence intervals entirely below zero, and treating
honeypots as −100 % cut the mean by about 8 points. Not passed.

**Later tests (October–November 2026).** The same pattern repeated outside the
call stream. Large-cap tokens with a fixed ladder exit lost on the full set and on a
held-out third; the first apparent "+72 % vs −45 %" there was selection by the
future. Wallet copying failed on latency: whatever skill the wallets had was gone
after a 30–120 s copy delay. A cross-exchange funding spread was real in gross terms
(+11.6 %/yr on notional in exploration) but did not clear the pre-registered bar on
capital after fees. A third-party launch-check filter could not be evaluated: it
covered only 31 % of the tokens (stop rule: more than 50 % unchecked), so no outcomes
were computed.

**A measurement warning that arrived late.** The older outcome series for delivered
calls anchored on the price before the message was sent and overstated peak multiples
about 2.4x (median peak x3.21 vs x1.33 on the corrected series; share >= 5x 38.8 % vs
9.7 %, n=1 027). A recheck found no positive lead that depended on the old series.

## What this means

- No selection rule (liquidity, flow, momentum, multi-chat confirmation, caller
  track record, LLM judgement) beat the "buy everything liquid" control by a margin
  that survived the pre-registered bar.
- The control itself loses money after realistic fills: the base rate of these calls
  is negative.
- Positive means appeared repeatedly and were always explained by one to three
  extreme tokens, look-ahead, candle-based exits, or ignoring unsellable tokens.

The tooling in this repository is what remains useful: an honest outcome engine and
metrics that make these failure modes visible. See METHODOLOGY.md.

## Why it stopped

On 2026-12-01 the paper trading, Telegram collection and all scheduled jobs were
frozen by the owner. The reason in the decision log: the last forward paper run had
no stable positive result over 4 weeks (−8.85 %, −11.24 % without the top-3 trades),
and the remaining runs were consuming server CPU and memory for no new information.
The data was compressed and kept, not deleted, and the setup can be restarted, but no
new test is planned. This repository is the public end of the project.
