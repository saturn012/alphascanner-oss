# Results: no edge found

About four months of collection, paper trading and replay on EVM (mostly BSC and
Base) memecoin calls from Telegram chats. Source chats are not named here on purpose.
Numbers come from the project's conclusions registry; identifiers like "A216" are the
internal task numbers of each pre-registered test.

> Not financial advice. These are paper results with realistic fills; real trading
> would add fees, failed transactions and worse slippage.

## Summary

| Test | Population | Result | Verdict |
|---|---|---|---|
| Forward paper fund driven by an LLM agent (A216, 4-day window) | 41 positions | $1000 → $633 (**−36.7 %**); 22 % winners; median x0.50; halves −27 % / −50 % | closed |
| Same window, baselines, same simulator | all calls with liquidity >= $8K (n=725); rule mechanics (n=262); a signal bot (n=21) | −29.7 %; −36.5 %; −27 % | no baseline is positive |
| Paper, 10-day window, 20 strategy profiles | 2 134 closed trades | median per trade negative for **all 20** profiles; overall median −15.2 %, mean −1.07 % | closed |
| Exit rules on tick replay (A189) | frozen snapshot | every tested rule negative, e.g. trail 20 % after x1.5: −17.5 % (CI [−28.4; −6.0]), n=82 | closed |
| Holdout of the only positive slice (A214) | 597 untouched positions | 5 %-trimmed mean −13.8 % … −16.6 % (CIs below zero) in all four scenarios | closed |
| "Two independent chats" signal (A210) | n=597 | +15.9 % vs −9.6 % was look-ahead; honest entry: mean without top-3 −6.8 % (CI [−10.0; −3.7]) | retracted |

## Details

**A216, LLM paper fund.** An agent picked positions from the live call stream with a
$1000 virtual capital over four days. End capital $633 (−36.7 %), or $529 (−47 %) if
the three positions still open at the end are counted as zero. 41 positions, 22 %
profitable, median outcome x0.50; without the top-3 trades −$544 on $1250 invested;
both halves negative. Against equal execution the fund's selection ranked in the 10th
percentile versus "all calls with liquidity >= $8K" and the 26th versus the rule
mechanics. The success bar fixed before the result (>= 95th percentile, capital
>= $1000, mean without top-3 > 0) failed on every point.

**10-day paper window.** 2 134 closed trades across 20 profiles. The median trade was
negative for every profile. The window total looked only slightly negative because of
one token that returned +2939 % … +4218 % in three profiles (+$1015.8 combined at $10
per entry). Without that one token the window is −$1245.1 instead of −$229.3, and
profile means range from −17.3 % to +0.5 %.

**A189, ticks vs candles.** Exit rules that looked positive on candles were replayed
on minute ticks with costs inside (entry x1.028, exit `min(level, tick) × 0.97`). All
of them turned negative; the only positive slice (+16.3 %, n=617, CI touching zero)
was sent to a holdout.

**A214, holdout.** That slice was tested on 597 positions nobody had looked at, with
a pre-registered rule and no parameter grid. Means were slightly positive in some
scenarios (+1.1 % … +11.4 %) but were carried by a few tokens: the 5 %-trimmed mean
was −13.8 % to −16.6 % with confidence intervals entirely below zero, and treating
honeypots as −100 % cut the mean by about 8 points. Not passed.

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
