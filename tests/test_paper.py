from alphascanner.paper.trader import PaperTrader


def _setup(conn, honeypot):
    conn.execute("INSERT INTO candidates(chain, ca, first_seen_ts) VALUES ('bsc', 'x', 1000)")
    conn.execute("INSERT INTO snapshots(candidate_id, ts, source, liquidity_usd, honeypot) VALUES (1, 1010, 't', 50000, ?)",
                 (honeypot,))
    conn.execute("""INSERT INTO scores(candidate_id, decided_at, snapshot_id, quality, actionability, confidence,
                    route, reasons_json, rule_version) VALUES (1, 1010, 1, 0, 0, 0, 'no_send', '[]', 't')""")
    conn.execute("INSERT INTO prices(chain, ca, ts, price) VALUES ('bsc', 'x', 1020, 0)")
    conn.execute("INSERT INTO prices(chain, ca, ts, price) VALUES ('bsc', 'x', 1030, 1.0)")
    conn.commit()


def test_honeypot_with_single_tick_is_minus_100(conn, cfg):
    _setup(conn, "bad")
    trader = PaperTrader(conn, cfg)
    trader.run_over_stored_ticks()
    rows = conn.execute("SELECT r, exit_reason FROM paper_positions").fetchall()
    assert rows and all(r["r"] == -1.0 and r["exit_reason"] == "honeypot" for r in rows)


def test_zero_price_is_never_an_entry(conn, cfg):
    _setup(conn, "ok")
    trader = PaperTrader(conn, cfg)
    trader.run_over_stored_ticks()
    assert {r["opened_at"] for r in conn.execute("SELECT opened_at FROM paper_positions")} == {1030}
