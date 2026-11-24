"""End-to-end: the demo pipeline on the committed synthetic data, paper == replay."""

import json
from pathlib import Path

from alphascanner.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_demo_pipeline(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ALPHASCANNER_DB", str(tmp_path / "demo.db"))
    ex = ROOT / "examples"
    for args in (["import-messages", str(ex / "messages.jsonl")], ["parse"],
                 ["import-snapshots", str(ex / "snapshots.csv")], ["import-prices", str(ex / "prices.csv")],
                 ["score"]):
        assert main(args) == 0
    capsys.readouterr()
    assert main(["paper"]) == 0
    paper = capsys.readouterr().out.splitlines()
    assert main(["replay"]) == 0
    replay = capsys.readouterr().out.splitlines()
    stats = json.loads(paper[-1])["stats"]
    assert stats["opened"] > 0
    # the same engine and fills: paper and replay summaries are identical
    assert paper[0].split(": ", 1)[1] == replay[0].split(": ", 1)[1].rsplit(" no_fresh_price", 1)[0]
