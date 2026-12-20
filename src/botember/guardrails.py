"""Guardrails: secret redaction, daily cost cap, approval prompts."""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import date
from pathlib import Path
from typing import Any, Callable

from .errors import CostCapExceeded

# --------------------------------------------------------------------------
# Secret redaction
# --------------------------------------------------------------------------

_SECRET_PATTERNS = [
    # Authorization: Bearer <token>
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{8,}"),
    # Common API-key shapes: sk-..., sk-or-..., gsk_..., AIza...
    re.compile(r"\b(sk-(?:or-|ant-)?|gsk_|AIza)[A-Za-z0-9._\-]{8,}"),
    # key=value / "api_key": "value" style
    re.compile(
        r"(?i)((?:api[_-]?key|access[_-]?token|secret|password)[\"']?\s*[:=]\s*[\"']?)"
        r"[^\s\"',}]{6,}"
    ),
]


def redact(text: str) -> str:
    """Replace anything that looks like a secret with ``***``.

    Applied to traces, logs and error messages. API keys are read from
    environment variables only and are never stored by BotEmber, but tool
    output or provider errors could echo one back — this is the safety net.
    """
    if not text:
        return text
    out = text
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub(lambda m: m.group(1) + "***", out)
    return out


# --------------------------------------------------------------------------
# Cost estimation + daily cap
# --------------------------------------------------------------------------

# USD per 1M tokens as (prompt, completion). Only a few well-known paid
# models are listed; free and unknown models estimate to 0. Prices change
# often — this is an *estimate* for the budget guardrail, not billing.
# Override per-bot with Bot(price_table={...}).
DEFAULT_PRICE_TABLE: dict[str, tuple[float, float]] = {
    "openai:gpt-4o-mini": (0.15, 0.60),
    "openai:gpt-4o": (2.50, 10.00),
}


def estimate_cost(
    model_key: str,
    prompt_tokens: int,
    completion_tokens: int,
    price_table: dict[str, tuple[float, float]] | None = None,
) -> float:
    """Estimate USD cost for one response. Free/unknown models cost 0."""
    table = {**DEFAULT_PRICE_TABLE, **(price_table or {})}
    if model_key.endswith(":free") or "/free" in model_key:
        return 0.0
    prompt_price, completion_price = table.get(model_key, (0.0, 0.0))
    return (
        prompt_tokens * prompt_price + completion_tokens * completion_price
    ) / 1_000_000


def default_data_dir() -> Path:
    """Directory for BotEmber's local state (memory DB, cost ledger).

    ``BOTEMBER_HOME`` overrides it; otherwise ``~/.botember``. Uses
    :class:`pathlib.Path` throughout so paths are correct on Windows too.
    """
    override = os.environ.get("BOTEMBER_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".botember"


class CostTracker:
    """Persists estimated spend per day in a small JSON ledger.

    The ledger lives at ``~/.botember/cost.json`` by default and only
    stores dates and dollar estimates — never keys or messages.
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_data_dir() / "cost.json"
        self._lock = threading.Lock()

    def _load(self) -> dict[str, float]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(k): float(v) for k, v in data.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def spent_today(self, today: date | None = None) -> float:
        """Estimated USD spent today (local date)."""
        key = (today or date.today()).isoformat()
        return self._load().get(key, 0.0)

    def add(self, amount: float, today: date | None = None) -> float:
        """Record ``amount`` USD of estimated spend; returns today's total."""
        if amount <= 0:
            return self.spent_today(today)
        key = (today or date.today()).isoformat()
        with self._lock:
            data = self._load()
            data[key] = data.get(key, 0.0) + amount
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            return data[key]

    def check(self, cap: float | None, today: date | None = None) -> None:
        """Raise :class:`CostCapExceeded` if today's estimate hit ``cap``."""
        if cap is None:
            return
        spent = self.spent_today(today)
        if spent >= cap:
            raise CostCapExceeded(
                f"Daily cost cap reached: estimated ${spent:.4f} spent today, "
                f"cap is ${cap:.2f} (max_cost_per_day). "
                "Raise the cap or wait until tomorrow."
            )


# --------------------------------------------------------------------------
# Approval for dangerous tools
# --------------------------------------------------------------------------

ApprovalCallback = Callable[[str, dict[str, Any]], bool]


def cli_approval(tool_name: str, arguments: dict[str, Any]) -> bool:
    """Default approval: ask on the terminal. Anything but yes = no."""
    print(f"\n⚠️  Tool '{tool_name}' wants to run with arguments:")
    print(f"    {redact(json.dumps(arguments, default=str))}")
    try:
        answer = input("    Approve? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"y", "yes"}
