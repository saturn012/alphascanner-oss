#!/usr/bin/env bash
# Offline demo on synthetic data: no Telegram, no network, no secrets.
set -euo pipefail
cd "$(dirname "$0")/.."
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
