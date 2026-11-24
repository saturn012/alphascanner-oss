"""Execution layer — DISABLED by default.

Only the provider contract, hard limits with a file kill switch and a dry-run
provider ship here. No live trading provider is included. Enabling execution
requires BOTH ``exec.enabled = true`` in the config AND the environment variable
``ALPHASCANNER_ENABLE_LIVE=1``; otherwise :func:`get_provider` refuses.
"""

from __future__ import annotations

import os
from typing import Any

from .dry_run import DryRunProvider
from .provider import Provider


class ExecutionDisabled(RuntimeError):
    pass


def get_provider(cfg: dict[str, Any]) -> Provider:
    ec = cfg.get("exec") or {}
    if not ec.get("enabled") or os.environ.get("ALPHASCANNER_ENABLE_LIVE") != "1":
        raise ExecutionDisabled("execution is disabled (exec.enabled=false or ALPHASCANNER_ENABLE_LIVE!=1)")
    if ec.get("provider", "dry_run") == "dry_run":
        return DryRunProvider()
    raise ExecutionDisabled(f"provider {ec.get('provider')!r} is not shipped; implement Provider yourself")
