import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("privacy_check", ROOT / "scripts" / "privacy_check.py")
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def test_detects_each_category(tmp_path):
    bad = tmp_path / "bad.txt"
    real_like = "0x" + "3f" * 20
    bad.write_text("\n".join([
        "chat" + "_id = 123456789", "-100" + "5550001111", "ask " + "@" + "someone_here", "see t" + ".me/somewhere",
        "/ho" + "me/user/x", real_like, "\u043f\u0440\u0438\u0432\u0435\u0442",
    ]), encoding="utf-8")
    kinds = {f[0] for f in pc.scan([bad])}
    assert {"chat_id", "handle", "tme_link", "home_path", "evm_addr", "cyrillic"} <= kinds


def test_ignores_decorators_and_synthetic_addresses(tmp_path):
    ok = tmp_path / "ok.py"
    ok.write_text("@" + "dataclass\nclass A: ...\nCA = '0x" + "a1".rjust(40, "0") + "'\n", encoding="utf-8")
    assert pc.scan([ok]) == []
