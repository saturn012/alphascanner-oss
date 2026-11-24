import json

from alphascanner import config
from alphascanner.replay.engine import rule_from_config


def test_rule_is_replaced_not_merged(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPHASCANNER_DB", raising=False)
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"database": str(tmp_path / "x.db"), "paper": {"rule": {"name": "ladder"}}}))
    cfg = config.load(p)
    assert cfg["paper"]["rule"] == {"name": "ladder"}
    assert rule_from_config(cfg["paper"]["rule"])["targets"][0] == [2.0, 0.4]
    assert cfg["paper"]["entry_slippage"] == 1.028
