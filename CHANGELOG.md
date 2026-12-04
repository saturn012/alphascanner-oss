# Changelog

## 0.1.1 (2026-12-04)

Documentation only: the end of the story.

- `docs/RESULTS.md`: results of the last tests (large-cap tokens, wallet copying,
  funding spread, launch-check coverage), the outcome-series warning, the last
  forward paper run and why the project was frozen on 2026-12-01.
- `README.md`: timeline, frozen status; project length corrected to about 5.5 months.

## 0.1.0 (2026-11-24)

First public release: a clean, English re-implementation of the AlphaScanner
research tools. The research result is negative: 4 months, no edge found (see
[docs/RESULTS.md](docs/RESULTS.md)).

- `collector`: Telegram collector (optional, Telethon) and an offline JSONL importer.
  Session files are created owner-only.
- `parser`: contract-address and call parsing; the first human mention of an address
  is the call.
- `scoring`: Q/A/C scores and routes from the first market snapshot taken within the
  snapshot window after the call.
- `paper` and `replay`: one shared exit engine (`ExitState`), selected-vs-control
  measurement, bootstrap CIs, top-N exclusion and both-halves checks.
- `exec`: provider interface, limits, kill switch and a dry-run provider; disabled by
  default, and no live provider ships.
- `scripts/demo.sh`: offline demo on synthetic data; `scripts/privacy_check.py`.
- Docs: README, SETUP, METHODOLOGY, RESULTS, PRUNED.
- License: MIT.
