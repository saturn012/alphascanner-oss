# What was left out

This repository is a clean re-implementation, not a copy. The private repositories
(about 3 900 tracked files across collection/analysis, execution and documentation)
were read, and only the reusable core was rewritten here in English. No history was
carried over.

## Ported (rewritten)

| Here | From the private code |
|---|---|
| `collector.telegram`, `collector.store` | Telethon collector: append-only ingest, per-chat watermark, session lock |
| `collector.jsonl` | new: offline import so everything runs without Telegram |
| `parser.calls`, `parser.ledger` | address / chain / ticker / bot-card parsing; first-human-mention rule |
| `scoring.score` | Q/A/C scoring and routes (last production weights, with the reasons for two removed components) |
| `replay.engine`, `replay.metrics` | the tick replay engine and metrics library used for every final number |
| `replay.run`, `paper.trader` | unified fill model; paper and replay share one exit engine |
| `paper.market` | public market-data snapshot client |
| `exec.provider`, `exec.limits`, `exec.dry_run` | provider contract, hard limits, kill switch; dry-run only |
| `docs/*` | condensed from the conclusions registry, pre-registrations and decision log |

## Not ported

| What | Why |
|---|---|
| List of source chats, chat ids, handles, links, caller names | private; replaced by `sources` placeholders and anonymous `chat_key`s |
| Collected data: databases, raw exports, logs, journals, frozen snapshots | private data; replaced by synthetic `examples/` |
| Telegram sessions, API credentials, wallet keys and addresses, provider keys | secrets |
| Live pipeline: delivery to chats, alert routing, dashboards, live/paper deploy units, migration scripts | tied to one server and private chats; not needed to reproduce the method |
| Live execution providers and swap routers, on-chain contracts | execution is out of scope for a negative result; only the safety interface ships |
| LLM paper-fund agent and prompts | private prompts and accounts; described as an option in SETUP.md |
| Around 250 one-off research scripts and task folders, hypothesis notebooks, dashboards | one-off experiments; their conclusions are in RESULTS.md |
| Duplicated engines (several older replay and paper simulators) | superseded by the single `ExitState` engine |
| Alternate scoring generations and experimental routers | dead code; only the last version is ported |
| Unrelated studies (funding-rate spreads, launch-check tooling, hackathon and content materials) | outside the call-scanner scope |
| Server paths, user names, internal task documents and private reports | private; references removed |
| Private test fixtures built from real messages | replaced by synthetic tests |
