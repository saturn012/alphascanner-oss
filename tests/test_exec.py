import pytest

from alphascanner.exec import ExecutionDisabled, get_provider
from alphascanner.exec.limits import Limits


def test_execution_disabled_by_default(cfg, monkeypatch):
    monkeypatch.delenv("ALPHASCANNER_ENABLE_LIVE", raising=False)
    with pytest.raises(ExecutionDisabled):
        get_provider(cfg)
    cfg["exec"]["enabled"] = True
    with pytest.raises(ExecutionDisabled):
        get_provider(cfg)


def test_dry_run_needs_both_switches_and_is_idempotent(cfg, monkeypatch):
    cfg["exec"]["enabled"] = True
    monkeypatch.setenv("ALPHASCANNER_ENABLE_LIVE", "1")
    prov = get_provider(cfg)
    assert prov.buy("bsc", "t", 3, intent_key="k") == prov.buy("bsc", "t", 3, intent_key="k")


def test_limits_and_kill_switch(tmp_path):
    lim = Limits(kill_switch=tmp_path / "STOP")
    ok = dict(amount_usd=3, price_impact=0.01, spent_today_usd=0, open_positions=0)
    assert lim.check_buy(**ok).allowed
    assert not lim.check_buy(**{**ok, "amount_usd": 50}).allowed
    assert not lim.check_buy(**{**ok, "price_impact": 0.2}).allowed
    lim.engage("test")
    assert not lim.check_buy(**ok).allowed and lim.check_sell().allowed
    lim.engage("test", manual=True)
    assert not lim.check_sell().allowed
    lim.release()
    assert lim.check_buy(**ok).allowed
