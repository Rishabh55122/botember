"""A scripted fake provider for demos and tests — no API key, no network.

Examples use this for their ``--demo`` mode so anyone can prove BotEmber
works before getting a key. It is also handy for unit-testing your own bots.
"""

from __future__ import annotations

import json
from typing import Any, Callable

# A scripted response is either a normalized-response dict or a callable
# receiving the outgoing messages and returning one.
ScriptedResponse = dict[str, Any] | Callable[[list[dict[str, Any]]], dict[str, Any]]


def text_response(content: str, *, prompt_tokens: int = 10, completion_tokens: int = 10) -> dict[str, Any]:
    """Build a fake final-answer response."""
    return {
        "content": content,
        "tool_calls": [],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


def tool_call_response(
    name: str,
    arguments: dict[str, Any] | str,
    *,
    call_id: str = "call_demo_1",
    prompt_tokens: int = 10,
    completion_tokens: int = 10,
) -> dict[str, Any]:
    """Build a fake response in which the model calls one tool."""
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments)
    return {
        "content": "",
        "tool_calls": [{"id": call_id, "name": name, "arguments": arguments}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


def last_tool_result(messages: list[dict[str, Any]]) -> str:
    """Return the most recent tool-result content in ``messages`` (or '')."""
    for message in reversed(messages):
        if message.get("role") == "tool":
            return str(message.get("content") or "")
    return ""


class ScriptedTransport:
    """Transport that replays scripted responses in order.

    Accepts responses in BotEmber's normalized shape (see
    :func:`text_response` / :func:`tool_call_response`) and adapts them to
    the raw OpenAI-compatible shape the provider client expects. Also
    records every request in ``self.requests`` for assertions.
    """

    def __init__(self, responses: list[ScriptedResponse]) -> None:
        self._responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    def __call__(
        self, url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float
    ) -> tuple[int, dict[str, Any]]:
        self.requests.append({"url": url, "payload": payload})
        if not self._responses:
            raise AssertionError(
                "ScriptedTransport ran out of scripted responses "
                f"(request #{len(self.requests)})."
            )
        scripted = self._responses.pop(0)
        if callable(scripted):
            scripted = scripted(payload.get("messages") or [])
        if "choices" in scripted:  # already raw OpenAI shape
            return 200, scripted
        message: dict[str, Any] = {"role": "assistant", "content": scripted.get("content", "")}
        calls = scripted.get("tool_calls") or []
        if calls:
            message["tool_calls"] = [
                {
                    "id": call.get("id", f"call_{i}"),
                    "type": "function",
                    "function": {
                        "name": call.get("name", ""),
                        "arguments": call.get("arguments", "{}"),
                    },
                }
                for i, call in enumerate(calls)
            ]
        return 200, {"choices": [{"message": message}], "usage": scripted.get("usage", {})}
