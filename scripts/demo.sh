#!/usr/bin/env bash
# Offline demo on synthetic data: no Telegram, no network, no secrets.
set -euo pipefail
cd "$(dirname "$0")/.."
# the demo must never touch a real database, session or execution switch
unset ALPHASCANNER_DB ALPHASCANNER_TG_API_ID ALPHASCANNER_TG_API_HASH ALPHASCANNER_TG_SESSION ALPHASCANNER_ENABLE_LIVE
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
PY="${PYTHON:-python3}"
CFG=configs/demo.example.json
rm -rf out/demo
mkdir -p out/demo

run() { echo "+ alphascanner $*"; "$PY" -m alphascanner --config "$CFG" "$@"; }

run import-messages examples/messages.jsonl
run parse
run import-snapshots examples/snapshots.csv
run import-prices examples/prices.csv
run score
run paper
run replay
echo "demo finished: database in out/demo/alphascanner.db (synthetic data, not a result)"
