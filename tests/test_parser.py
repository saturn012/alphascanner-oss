from alphascanner.collector.store import RawMessage, insert_message
from alphascanner.parser.calls import extract_calls, infer_chain, parse_bot_card, parse_honeypot, parse_num
from alphascanner.parser.ledger import parse_new_messages

CA = "0x" + "a1".rjust(40, "0")


def test_extract_evm_call_with_chain_and_ticker():
    calls = extract_calls(f"New call $DEMO on bsc\nCA: {CA.upper().replace('0X', '0x')}")
    assert len(calls) == 1
    assert calls[0].ca == CA and calls[0].chain == "bsc" and calls[0].ticker == "DEMO"


def test_tx_hash_is_not_a_contract():
    assert extract_calls("tx 0x" + "ab" * 32) == []


def test_plain_text_is_not_solana():
    assert extract_calls("this is a perfectly ordinary sentence without addresses") == []


def test_numbers_and_flags():
    assert parse_num("12.5k") == 12_500
    assert parse_num("1.2M") == 1_200_000
    assert infer_chain("launching on base today") == "base"
    assert infer_chain("nothing here") is None
    assert parse_honeypot("Honeypot: yes") == "bad"
    assert parse_honeypot("Honeypot: no") == "ok"
    card = parse_bot_card("MC: $120K | Liq: $25K")
    assert card["market_cap"] == 120_000 and card["liquidity_usd"] == 25_000


def test_first_human_mention_is_the_call(conn):
    insert_message(conn, RawMessage("chat_a", 1, 100, f"{CA} bsc", sender_name="example_bot", is_bot=True))
    insert_message(conn, RawMessage("chat_a", 2, 200, f"{CA} on bsc", sender_name="caller_01"))
    insert_message(conn, RawMessage("chat_b", 1, 300, f"{CA} on bsc", sender_name="caller_02"))
    stats = parse_new_messages(conn)
    assert stats["new_candidates"] == 1
    cand = conn.execute("SELECT * FROM candidates").fetchone()
    assert cand["first_seen_ts"] == 200 and cand["first_chat_key"] == "chat_a"
    # idempotent: a second pass adds nothing
    assert parse_new_messages(conn)["mentions"] == 0


def test_late_older_call_becomes_the_only_first(conn):
    insert_message(conn, RawMessage("chat_a", 1, 500, f"$LATE {CA} on bsc", sender_name="caller_01"))
    parse_new_messages(conn)
    insert_message(conn, RawMessage("chat_b", 7, 100, f"$EARLY {CA} on bsc", sender_name="caller_02"))
    parse_new_messages(conn)
    firsts = conn.execute("SELECT chat_key FROM mentions WHERE is_first=1").fetchall()
    assert [r["chat_key"] for r in firsts] == ["chat_b"]
    cand = conn.execute("SELECT * FROM candidates").fetchone()
    assert (cand["first_seen_ts"], cand["ticker"], cand["first_caller"]) == (100, "EARLY", "caller_02")


def test_insert_is_append_only(conn):
    assert insert_message(conn, RawMessage("chat_a", 1, 100, "first"))
    assert not insert_message(conn, RawMessage("chat_a", 1, 100, "edited later"))
    assert conn.execute("SELECT text FROM messages").fetchone()["text"] == "first"


def test_default_chain_is_lowercased():
    calls = extract_calls("0x" + "ab" * 20, default_chain="BSC")
    assert calls[0].chain == "bsc"
