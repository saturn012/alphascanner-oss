import pytest

from alphascanner.replay.engine import ExitState, clean_bad_ticks, rule_fixed_target, rule_trail, simulate
from alphascanner.replay.metrics import summarize


def test_stop_fills_at_tick_not_better_than_stop():
    rule = dict(timeout=10_000, stop=0.6, targets=[], exit_mult=1.0)
    res = simulate(1.0, [(1, 0.9), (2, 0.3)], rule)
    assert res["status"] == "stop" and res["r"] == pytest.approx(-0.7)


def test_target_and_exit_slippage():
    res = simulate(1.0, [(1, 1.2), (2, 1.5)], rule_fixed_target(share=1.0, fill="level"))
    assert res["status"] == "target" and res["r"] == pytest.approx(1.35 * 0.97 - 1)


def test_honeypot_is_minus_100():
    assert simulate(1.0, [(1, 10.0)], rule_trail(), sellability="honeypot")["r"] == -1.0


def test_trail_and_censoring():
    res = simulate(1.0, [(1, 2.0), (2, 1.5)], dict(rule_trail(), exit_mult=1.0, fill="tick"))
    assert res["status"] == "trail" and res["r"] == pytest.approx(0.5)
    res = simulate(1.0, [(1, 1.1)], rule_trail())
    assert res["censored"] and res["status"] == "end"


def test_state_roundtrip_gives_same_result():
    path = [(i, 1 + 0.1 * i) for i in range(1, 8)] + [(9, 1.0)]
    whole = simulate(1.0, path, rule_trail())
    st = ExitState(pin=1.0, rule=rule_trail())
    for at, p in path:
        st = ExitState.from_dict(st.to_dict())
        if st.step(at, p):
            break
    st.finish()
    assert st.r == pytest.approx(whole["r"])


def test_timeout_counts_from_entry():
    rule = dict(timeout=100, stop=0.5, targets=[[2.0, 1.0]], exit_mult=1.0, fill="level")
    res = simulate(1.0, [(150, 3.0)], rule, entry=(0, 1.0))
    assert res["status"] == "end" and res["exits"] == []
    assert abs(res["r"]) < 1e-9  # gap past the timeout: marked to the entry price, not dropped


def test_clean_bad_ticks_removes_point_glitch_only():
    path = [(1, 1.0), (2, 50.0), (3, 1.0), (4, 1.1)]
    clean, removed = clean_bad_ticks(path)
    assert removed == 1 and [p for _, p in clean] == [1.0, 1.0, 1.1]


def test_summary_verdicts():
    recs = [dict(r=r, opened_at=i) for i, r in enumerate([-0.5, -0.4, -0.3, 9.0, -0.2, -0.6])]
    s = summarize(recs, "x", lookahead_free=True)
    assert s["mean"] > 0 and s["median"] < 0 and s["verdict"] == "closed"
    assert summarize(recs, "x", lookahead_free=False)["verdict"] == "invalid_lookahead"
