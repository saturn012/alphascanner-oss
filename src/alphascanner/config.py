"""Configuration loading.

Configs are plain JSON. Only ``configs/*.example.json`` files are tracked in git;
copy one to ``configs/config.json`` (git-ignored) and fill in your own values.
Environment variables override secrets so they never have to live in a file.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "database": "data/alphascanner.db",
    "telegram": {
        "api_id": "",
        "api_hash": "",
        "session_path": "data/telegram",
        "initial_backfill_hours": 24,
        "per_chat_limit": 500,
    },
    "sources": [],
    "parser": {
        "known_bots": ["example_bot"],
        "default_chain": None,
    },
    "scoring": {
        "max_snapshot_lag_seconds": 900,
        "active_chains": ["bsc", "base", "ethereum"],
    },
    "paper": {
        "run_id": "paper-demo",
        "usd_per_trade": 10.0,
        "entry_slippage": 1.028,
        "max_price_age_seconds": 120,
        "routes": ["watch_candidate", "promotion_review"],
        "control_min_liquidity_usd": 8000,
        "rule": {"name": "trail", "activate": 1.5, "trail": 0.2, "stop": 0.6, "timeout_hours": 72},
    },
    "exec": {
        "enabled": False,
        "provider": "dry_run",
        "kill_switch_path": "data/EXEC_STOP",
        "min_position_usd": 2.0,
        "max_position_usd": 5.0,
        "max_daily_usd": 50.0,
        "max_open_positions": 5,
        "max_price_impact": 0.05,
    },
}

ENV_OVERRIDES = {
    ("telegram", "api_id"): "ALPHASCANNER_TG_API_ID",
    ("telegram", "api_hash"): "ALPHASCANNER_TG_API_HASH",
    ("telegram", "session_path"): "ALPHASCANNER_TG_SESSION",
}


def _merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load(path: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load a config file on top of the defaults, then apply env overrides."""
    cfg = copy.deepcopy(DEFAULTS)
    if path:
        with open(path, encoding="utf-8") as fh:
            user = json.load(fh)
        cfg = _merge(cfg, user)
        if "rule" in (user.get("paper") or {}):
            # an exit rule is replaced as a whole: keys of the default rule do not apply to others
            cfg["paper"]["rule"] = copy.deepcopy(user["paper"]["rule"])
    for (section, key), env in ENV_OVERRIDES.items():
        if os.environ.get(env):
            cfg[section][key] = os.environ[env]
    if os.environ.get("ALPHASCANNER_DB"):
        cfg["database"] = os.environ["ALPHASCANNER_DB"]
    Path(cfg["database"]).parent.mkdir(parents=True, exist_ok=True)
    return cfg
