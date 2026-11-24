# Setup

Step by step, from a fresh machine to a running collector, paper trader and replay.
Everything below uses placeholders: `/opt/alphascanner` for the checkout and a
system user `alphascanner`. Replace them with your own.

> Not financial advice. Run paper mode only; execution is disabled by default.

## 1. Python and virtualenv

Python 3.10+ is required (CI uses 3.12).

```bash
git clone <this-repo-url> /opt/alphascanner
cd /opt/alphascanner
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev,telegram]"     # telethon only needed for live collection
scripts/demo.sh                      # sanity check, offline
```

## 2. Configuration

```bash
cp configs/config.example.json configs/config.json   # configs/*.json is git-ignored
```

All commands accept `--config configs/config.json`. Secrets can come from the
environment instead of the file:

| Variable | Meaning |
|---|---|
| `ALPHASCANNER_TG_API_ID`, `ALPHASCANNER_TG_API_HASH` | Telegram API credentials |
| `ALPHASCANNER_TG_SESSION` | Path of the Telethon session (without `.session`) |
| `ALPHASCANNER_DB` | SQLite database path |
| `ALPHASCANNER_ENABLE_LIVE` | Must be `1` (together with `exec.enabled`) to obtain any execution provider |

## 3. Telegram API and session

1. Log in at `my.telegram.org` with **your own** account, open "API development
   tools" and create an application. You get an `api_id` (number) and `api_hash`.
2. Put them in `configs/config.json` or export the environment variables above.
3. Create the session interactively once:

   ```bash
   alphascanner --config configs/config.json login
   ```

   Telethon asks for the phone number and the login code. The session file
   (`data/telegram.session` by default) is a full login credential: keep it out of
   git (it is ignored), back it up privately, `chmod 600` it.
4. Only one process may use a session at a time. The collector takes a
   non-blocking lock on `<session>.lock` and exits if another run holds it.

The collector only reads. It never sends messages, joins chats or marks anything read.

## 4. Adding source chats

The project's own list of source chats is private and not included. Add yours to
`sources` in the config; the account from step 3 must already be a member:

```json
"sources": [
  {"chat": "<public username or numeric id of the chat>", "key": "source_a", "category": "callers"},
  {"chat": "<another chat>", "key": "source_b", "category": "bot_feed"}
]
```

- `chat` is anything Telethon's `get_entity` accepts.
- `key` is the stable, anonymous name stored in the database (`messages.chat_key`).
  Use neutral keys so a database export does not reveal your sources.
- `category` is free text for your own grouping.
- Set `"enabled": false` on an entry to pause it.

The first run backfills `telegram.initial_backfill_hours` (default 24 h); later runs
fetch only messages newer than the last stored id per chat. Then:

```bash
alphascanner --config configs/config.json collect
alphascanner --config configs/config.json parse
```

Messages from accounts listed in `parser.known_bots` (or flagged as bots by
Telegram) are stored as mentions but never create a call: the first **human**
mention is the call.

## 5. Optional: an LLM agent for parsing help and reports (Hermes)

During the project an open-source LLM agent (Hermes Agent) ran next to the
pipeline. It was **optional** and never on the decision path of the numbers. It
was used to:

- read the SQLite database and summarize the day's calls and paper positions;
- draft reports and pre-registration documents for human review;
- triage messages the regex parser could not classify.

To reproduce that setup, give any agent read-only access to the database file
(for example a copy, or `sqlite3 'file:data/alphascanner.db?mode=ro'`) and the
`docs/` folder. Keep the agent away from the Telegram session file and from any
execution keys. One lesson from the project: an LLM-driven paper fund was tested
like any other rule and lost money too (see RESULTS.md, "LLM paper fund").

## 6. Scheduling (cron or systemd)

Cron, every 5 minutes (example in `configs/crontab.example`):

```cron
*/5 * * * * cd /opt/alphascanner && .venv/bin/alphascanner --config configs/config.json collect && .venv/bin/alphascanner --config configs/config.json parse >> data/collect.log 2>&1
```

Systemd timer (examples in `configs/alphascanner-collect.service.example` and
`configs/alphascanner-collect.timer.example`):

```bash
sudo cp configs/alphascanner-collect.service.example /etc/systemd/system/alphascanner-collect.service
sudo cp configs/alphascanner-collect.timer.example /etc/systemd/system/alphascanner-collect.timer
sudo systemctl daemon-reload && sudo systemctl enable --now alphascanner-collect.timer
```

The session lock makes overlapping runs safe: a second run exits immediately.

## 7. Database

One SQLite file (`database` in the config, WAL mode). Tables:

| Table | Written by | Notes |
|---|---|---|
| `messages` | collector | append-only; unique `(chat_key, msg_id)`, never overwritten |
| `mentions` | parser | one row per address per message; `from_bot`, `is_first` |
| `candidates` | parser | one row per `(chain, ca)` with the first human mention |
| `snapshots` | you / market client | market state after the call: liquidity, volume, flow, honeypot |
| `scores` | scoring | Q/A/C, route, reasons, `rule_version`; append-only |
| `prices` | you / market client | price ticks `(chain, ca, ts, price)` |
| `paper_positions` | paper | serialized `ExitState`, result `r` |
| `state` | all | watermarks (last message id per chat, parser position) |

Snapshots and prices can be imported from CSV (`import-snapshots`, `import-prices`;
formats as in `examples/`). `alphascanner.paper.market` contains a small client for
the public DexScreener API that returns rows in the same shape; poll it from your
own scheduler and respect its rate limits.

Back up the database by copying it while no writer runs, or with
`sqlite3 data/alphascanner.db ".backup data/backup.db"`. Never commit it.

## 8. Paper trading

```bash
alphascanner --config configs/config.json score
alphascanner --config configs/config.json paper
```

- Entry: the first stored price at or after the decision time, no older than
  `paper.max_price_age_seconds` (default 120 s), times `entry_slippage` (1.028).
  Without a fresh price the entry is refused, never filled at an old price.
- Exit: `paper.rule` (default: trail 20 % from the peak once x1.5 is reached,
  stop x0.6, 72 h timeout), exit slippage 0.97, stops never fill better than the tick.
- Two groups always run side by side with the same execution: `selected` (routed by
  the scorer) and `control` (every candidate with liquidity >= `control_min_liquidity_usd`).
- Gas is reported separately, not inside per-trade returns.
- Change `paper.run_id` for every new pre-registered run.

## 9. Replay and measurements

```bash
alphascanner --config configs/config.json replay
```

Replays the same entries with the same `ExitState` over all stored ticks and prints,
per group: n, mean, median, share of winners, 95 % bootstrap CI, mean without the
top 1/3/5 trades, both halves of the period, censored count, and a verdict
(`alive` / `not_confirmed` / `closed` / `insufficient` / `invalid_lookahead`), plus
`selected − control` with a CI. Rules other than the default are in
`alphascanner/replay/engine.py` (`fixed_target`, `body2`, `ladder`).

For a measurement: freeze a copy of the database first, write down the rule and the
success bar (docs/METHODOLOGY.md), then run replay on the frozen copy.

## 10. Execution (disabled)

`alphascanner.exec` only ships the provider interface, hard limits (min/max
position, daily cap, open positions, price impact), a file kill switch and a
dry-run provider. `get_provider` refuses unless `exec.enabled` is `true` **and**
`ALPHASCANNER_ENABLE_LIVE=1`. No live trading provider is included, deliberately.
