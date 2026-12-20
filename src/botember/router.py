"""FreeModel Router: ordered fallback across providers/models.

Tries the primary model first; on rate limits (429), server errors
(5xx), timeouts, connection errors or a missing API key it moves to the
next fallback automatically and reports which model actually answered.
"""

from __future__ import annotations

import json
import re
from typing import Any

from .errors import BotEmberError, ProviderError
from .guardrails import redact
from .providers import ModelRef, ProviderClient, Transport, parse_model


class Router:
    """Fallback chain over one or more models."""

    def __init__(
        self,
        model: str,
        fallbacks: list[str] | None = None,
        *,
        transport: Transport | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.models: list[ModelRef] = [parse_model(model)]
        for fallback in fallbacks or []:
            ref = parse_model(fallback)
            if ref not in self.models:
                self.models.append(ref)
        self.client = ProviderClient(transport=transport, timeout=timeout)

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any], ModelRef, list[dict[str, Any]]]:
        """Return ``(response, model_that_answered, attempts)``.

        ``attempts`` records each model tried, for the trace. Raises
        :class:`ProviderError` if a non-retryable error occurs, or
        :class:`BotEmberError` summarising all failures if every model
        in the chain fails with a retryable error.
        """
        attempts: list[dict[str, Any]] = []
        failures: list[str] = []
        for ref in self.models:
            try:
                response = self.client.complete(ref, messages, tools)
            except ProviderError as exc:
                attempts.append(
                    {"model": ref.key, "ok": False, "error": redact(str(exc))}
                )
                if not exc.retryable:
                    raise
                failures.append(f"{ref.key}: {exc}")
                continue
            attempts.append({"model": ref.key, "ok": True})
            return response, ref, attempts
        raise BotEmberError(
            "All models failed. Tried: " + " | ".join(failures)
            + ". Check your API keys with `botember doctor`, or add a fallback model."
        )


def parse_tool_arguments(raw: Any) -> dict[str, Any]:
    """Parse tool-call arguments, repairing common free-model mistakes.

    Handles: already-a-dict, JSON in code fences, prose around the JSON,
    trailing commas, single-quoted strings and unquoted keys. Raises
    ``ValueError`` if nothing works — the agent loop feeds that back to
    the model as a tool error so it can retry.
    """
    if isinstance(raw, dict):
        return raw
    if raw is None or raw == "":
        return {}
    if not isinstance(raw, str):
        raise ValueError(f"Tool arguments must be a JSON object, got {type(raw).__name__}.")
    text = raw.strip()
    candidates = [text]
    # Strip markdown code fences.
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    if fenced != text:
        candidates.append(fenced.strip())
    # Extract the outermost {...} from surrounding prose.
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    repaired: list[str] = []
    for candidate in candidates:
        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)  # trailing commas
        repaired.append(fixed)
        # Single-quoted strings -> double-quoted.
        single_fixed = re.sub(r"'([^']*)'", r'"\1"', fixed)
        repaired.append(single_fixed)
        # Unquoted keys: {order_id: 123} -> {"order_id": 123}
        # Applied to both variants so combined damage still repairs.
        for variant in (fixed, single_fixed):
            repaired.append(re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', variant))
    for candidate in candidates + repaired:
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            return parsed
    raise ValueError(
        "Could not parse tool arguments as JSON. "
        f"Send a JSON object like {{\"arg\": \"value\"}}. Got: {raw[:200]!r}"
    )
