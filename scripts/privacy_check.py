#!/usr/bin/env python3
"""Privacy scan for the public tree. Exit code 1 if anything is found.

Checks every git-tracked file (or every file under the given paths) for:

* chat_id   — Telegram peer ids (``-100`` + digits) and long numbers next to
              chat/peer/channel/user id keywords;
* handle    — ``@name`` mentions (Python decorators at line start are ignored);
* tme_link  — ``t.me/`` and ``telegram.me/`` links;
* home_path — absolute ``/home/<user>`` and ``/root/`` paths;
* evm_addr  — 40-hex addresses that are not obviously synthetic (zero-padded);
* secret    — strings that look like Telegram bot tokens or ``api_hash`` values;
* cyrillic  — non-English text (the public tree is English-only);
* denylist  — terms from the local, git-ignored ``.privacy-denylist.txt``
              (private channel names, real chat ids, names; one per line).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = Path(__file__).resolve()
DENYLIST = ROOT / ".privacy-denylist.txt"

CHECKS = {
    "chat_id": re.compile(r"-100\d{7,13}|(?:chat|peer|channel|user)_?id\W{0,4}-?\d{6,}", re.I),
    "handle": re.compile(r"(?<![\w.`/])@[A-Za-z][A-Za-z0-9_]{3,}"),
    "tme_link": re.compile(r"\b(?:t|telegram)\.me/", re.I),
    "home_path": re.compile(r"/home/[A-Za-z_][\w.-]*|/root/"),
    "evm_addr": re.compile(r"0x[0-9a-fA-F]{40}(?![0-9a-fA-F])"),
    "secret": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b|api_hash\W{0,4}[0-9a-f]{32}", re.I),
    "cyrillic": re.compile(r"[\u0400-\u04FF]"),
}
DECORATOR = re.compile(r"^\s*@[A-Za-z_][\w.]*(\(|$)")


def tracked_files(paths: list[str]) -> list[Path]:
    if paths:
        out: list[Path] = []
        for p in map(Path, paths):
            out.extend(x for x in (p.rglob("*") if p.is_dir() else [p]) if x.is_file())
        return out
    res = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True,
                         text=True, check=True)
    return [ROOT / line for line in res.stdout.splitlines() if line]


def synthetic_addr(addr: str) -> bool:
    return addr[2:].count("0") >= 34


def load_denylist() -> list[str]:
    if not DENYLIST.exists():
        return []
    terms = [t.strip() for t in DENYLIST.read_text(encoding="utf-8").splitlines()]
    return [t for t in terms if t and not t.startswith("#") and len(t) >= 4]


def scan(files: list[Path]) -> list[tuple[str, str, int, str]]:
    deny = load_denylist()
    deny_re = re.compile("|".join(re.escape(t) for t in deny), re.I) if deny else None
    findings = []
    for path in files:
        if path.resolve() == SELF:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in CHECKS.items():
                for m in rx.finditer(line):
                    if name == "handle" and path.suffix == ".py" and DECORATOR.match(line):
                        continue
                    if name == "evm_addr" and synthetic_addr(m.group(0)):
                        continue
                    snippet = "<redacted secret>" if name == "secret" else m.group(0)[:60]
                    findings.append((name, rel, n, snippet))
            if deny_re:
                for _m in deny_re.finditer(line):
                    findings.append(("denylist", rel, n, "<redacted term>"))
    return findings


def main(argv: list[str]) -> int:
    files = tracked_files(argv)
    findings = scan(files)
    for name, rel, n, snippet in findings:
        print(f"{name:10} {rel}:{n}: {snippet}")
    counts = {k: 0 for k in [*CHECKS, "denylist"]}
    for f in findings:
        counts[f[0]] += 1
    print(f"privacy_check: scanned {len(files)} files, denylist terms: {len(load_denylist())}")
    print("privacy_check: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"privacy_check: {len(findings)} findings")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
