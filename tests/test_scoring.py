from alphascanner.scoring.score import score_all, score_snapshot

GOOD = dict(liquidity_usd=40_000, volume_1h=60_000, buys_1h=80, sells_1h=30, price_change_1h=20, honeypot="ok")


def test_honeypot_is_never_sent():
    *_, route, reasons = score_snapshot({**GOOD, "honeypot": "bad"}, chain="bsc", chats_before=1)
    assert route == "no_send" and reasons == ["HONEYPOT_EVIDENCE_BAD"]


def test_inactive_chain_is_never_sent():
    *_, route, _ = score_snapshot(GOOD, chain="solana", chats_before=1, active_chains=["bsc"])
    assert route == "no_send"


def test_good_snapshot_is_watch():
    q, a, c, route, _ = score_snapshot(GOOD, chain="bsc", chats_before=1)
    assert route in {"watch_candidate", "promotion_review"}


def test_score_uses_first_timely_snapshot_only(conn, cfg):
    conn.execute("INSERT INTO candidates(chain, ca, first_seen_ts) VALUES ('bsc', 'x', 1000)")
    # a snapshot taken too late (outcome already visible) must be ignored
    conn.execute("INSERT INTO snapshots(candidate_id, ts, source, liquidity_usd, honeypot) VALUES (1, 5000, 't', 99999, 'ok')")
    conn.commit()
    assert score_all(conn, cfg, now=1500) == {"pending": 1}
    assert conn.execute("SELECT count(*) FROM scores").fetchone()[0] == 0
    assert score_all(conn, cfg) == {"no_send": 1}
    row = conn.execute("SELECT reasons_json FROM scores").fetchone()
    assert "NO_TIMELY_SNAPSHOT" in row["reasons_json"]
