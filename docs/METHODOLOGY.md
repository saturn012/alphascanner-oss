# Methodology

How the project measured, and the traps it fell into before learning to avoid them.
Every rule here exists because breaking it once produced a "result" that later
disappeared.

## 1. Pre-registration

Before any number is computed for a new test, a short document is committed
(and its hash recorded) with:

- **the hypothesis** in one sentence and the population (which calls, which window);
- **the entry and exit rule** with all parameters fixed — no grids, no "best of";
- **the outcome base** (what each trade is compared with, see §2);
- **the success bar**, e.g. *mean without the top-3 trades > 0, its 95 % CI lower
  bound > 0, and both halves of the window > 0*;
- **the data cut**: a frozen copy of the database and a `T_ref` timestamp; data after
  `T_ref` is a reserve that nobody looks at until the test is over;
- **what happens on failure**: the idea is closed, not re-tuned on the same data.

A result that is computed first and pre-registered afterwards is reported as
exploratory, never as confirmed. In this repository the pieces map to:
`paper.run_id` (one id per registered run), `scores.rule_version`, and
`replay.metrics.summarize(..., lookahead_free=...)` which encodes the success bar.

## 2. Outcome base: what is a trade's return

- **Entry anchor**: the first observed price **at or after** the signal, no older than
  120 s, times entry slippage 1.028. Not the call price, not the lowest price of the
  next candle, not the price from a later fetch.
- **Exit**: one engine (`replay.engine.ExitState`) for paper and replay alike. Stops
  fill at `min(stop level, tick) × 0.97`, never better than the market.
- **Sellability**: a token that cannot be sold (honeypot) is **−100 %**, not the paper
  value it shows. In one holdout this alone moved the mean by about 8 points.
- **Censoring**: positions still open at the end of the window are marked to the last
  price and counted, never dropped.
- **Gas and fees outside the trade return** but reported on their own line.
- **Baselines with the same execution**: every selected group is compared with a
  control group (all calls with liquidity >= $8K) and with mechanical rules, all
  through the same simulator. "Selected minus control" carries its own CI.

## 3. What to report

For every group: n, mean, **median**, share of winners, 95 % bootstrap CI, mean
**without the top 1 / 3 / 5** trades, **both halves** of the window, number of censored
positions, and whether the selection condition is known at entry time. Means alone
were misleading again and again: outcomes have tails of thousands of percent and a
single token decided the sign of a whole window more than once.

## 4. Look-ahead (selecting by the future)

The most common way to fool yourself. Each of these happened in the project:

1. **Late features.** Liquidity fetched days after the call produced a clean "staircase"
   of outcomes by liquidity band. Both were consequences of the same later event.
   On liquidity taken ~5 minutes after the call the staircase was gone.
   Rule: features come from the first snapshot after the call, within a fixed lag
   (`scoring.max_snapshot_lag_seconds`); scoring on "latest" data is forbidden.
2. **Conditioning on a later event.** "Called in two or more independent chats" looked
   like +15.9 % vs −9.6 %. But the second chat appears later, often after the move.
   Entering honestly at the moment of the second mention gave a median of +0.8 % and a
   mean without top-3 of −6.8 % (CI [−10.0; −3.7]). The finding was retracted.
3. **Survivorship in the population.** Tokens that still have a price feed weeks later
   are the ones that did not die; sampling from them inflates everything.
4. **Selecting callers or chats by realized results on the same window.** Any caller
   ranking has to be computed on a window strictly before the one it is tested on.
5. **Tuning exits on candles.** Candle-based exits looked positive; replaying the same
   rules on ticks turned all of them negative (stops are hit inside the candle).
6. **Re-running until something passes.** Twenty profiles, several exit rules and a
   few filters are already hundreds of comparisons. Only the pre-registered rule counts.
7. **Moving the entry.** Pinning the entry to the call price, or to a price from a
   different trading pair, silently improves results. Pin the pair at entry.

## 5. Data hygiene

- Collection is append-only: messages are never overwritten or deleted, so a frozen
  copy can always be reproduced.
- Bad ticks: isolated x10 jumps that revert within one or two ticks are removed
  (`clean_bad_ticks`); genuine multi-x moves are kept.
- Bot cards are evidence, not calls: the first **human** mention defines the call time.
- Freeze before looking: run replay on a copy, record its hash, keep the reserve unseen.
