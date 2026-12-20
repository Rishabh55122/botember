"""Provider presets and the OpenAI-compatible HTTP client.

Zero dependencies: requests go through :mod:`urllib`. API keys are read
from environment variables only, at request time, and are never stored
or logged.
"""

from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from .errors import ConfigurationError, ProviderError
from .guardrails import redact

# A transport takes (url, headers, payload, timeout) and returns
# (http_status, parsed_json). Tests and demo mode inject a fake one.
Transport = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, dict[str, Any]]]


@dataclass(frozen=True)
class Preset:
    """Connection details for one OpenAI-compatible provider."""

    name: str
    base_url: str
    api_key_env: str | None  # None = no key needed (local Ollama)
    default_model: str  # used for a bare preset name like model="groq"
    signup_hint: str


# Default models are conveniences, not guarantees: providers retire and
# rename models. Override any time with "provider:model", e.g.
# Bot(model="groq:your-model-id"). No model here has been live-tested by
# the BotEmber test suite (tests use a mocked transport, no keys).
PRESETS: dict[str, Preset] = {
    "openrouter": Preset(
        name="openrouter",
        base_url="https://openrouter.ai/api/v1",
        api_key_env="OPENROUTER_API_KEY",
        default_model="openrouter/free",
        signup_hint="Get a free key at https://openrouter.ai/keys",
    ),
    "groq": Preset(
        name="groq",
        base_url="https://api.groq.com/openai/v1",
        api_key_env="GROQ_API_KEY",
        default_model="llama-3.1-8b-instant",
        signup_hint="Get a key at https://console.groq.com/keys",
    ),
    "gemini": Preset(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        api_key_env="GEMINI_API_KEY",
        default_model="gemini-2.5-flash-lite",
        signup_hint="Get a key at https://aistudio.google.com/apikey",
    ),
    "openai": Preset(
        name="openai",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        default_model="gpt-4o-mini",
        signup_hint="Get a key at https://platform.openai.com/api-keys",
    ),
    "ollama": Preset(
        name="ollama",
        base_url="http://localhost:11434/v1",
        api_key_env=None,
        default_model="llama3.1",
        signup_hint="Install Ollama from https://ollama.com and run: ollama pull llama3.1",
    ),
}


@dataclass(frozen=True)
class ModelRef:
    """A resolved (provider, model) pair."""

    provider: str
    model: str

    @property
    def key(self) -> str:
        """Canonical ``provider:model`` string, used in traces/cost table."""
        return f"{self.provider}:{self.model}"

    @property
    def preset(self) -> Preset:
        return PRESETS[self.provider]


def parse_model(spec: str) -> ModelRef:
    """Parse a model string into a :class:`ModelRef`.

    Accepted forms:

    - ``"provider:model"`` — e.g. ``"groq:llama-3.1-8b-instant"``
    - bare preset — ``"openrouter"``, ``"groq"``, ``"ollama"`` (uses the
      preset's configurable default model)
    - ``"openrouter/free"`` and other OpenRouter-style ids containing
      ``/`` — treated as OpenRouter model ids.
    """
    if not spec or not isinstance(spec, str):
        raise ConfigurationError(f"Model must be a non-empty string, got {spec!r}.")
    spec = spec.strip()
    if ":" in spec and "/" in spec.split(":", 1)[0]:
        # OpenRouter id with a variant suffix, e.g.
        # "meta-llama/llama-3.3-70b-instruct:free".
        return ModelRef("openrouter", spec)
    if ":" in spec:
        provider, model = spec.split(":", 1)
        provider = provider.strip().lower()
        model = model.strip()
        if provider not in PRESETS:
            raise ConfigurationError(
                f"Unknown provider '{provider}'. "
                f"Known providers: {', '.join(sorted(PRESETS))}. "
                "Use 'provider:model', e.g. 'openrouter:openrouter/free'."
            )
        if not model:
            model = PRESETS[provider].default_model
        return ModelRef(provider, model)
    lowered = spec.lower()
    if lowered in PRESETS:
        return ModelRef(lowered, PRESETS[lowered].default_model)
    if "/" in spec:
        # OpenRouter model ids look like "meta-llama/llama-3.3-70b:free"
        # or the router alias "openrouter/free".
        return ModelRef("openrouter", spec)
    raise ConfigurationError(
        f"Cannot parse model '{spec}'. Use 'provider:model' "
        f"(providers: {', '.join(sorted(PRESETS))}) or a bare preset name."
    )


def urllib_transport(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float
) -> tuple[int, dict[str, Any]]:
    """Default transport built on urllib (no third-party dependencies)."""
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, method="POST")
    request.add_header("Content-Type", "application/json")
    for key, value in headers.items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except ValueError:
            data = {"error": {"message": raw[:500]}}
        return exc.code, data
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as exc:
        raise ProviderError(
            f"Network error talking to provider: {redact(str(exc))}",
            retryable=True,
        ) from exc


class ProviderClient:
    """Calls one OpenAI-compatible chat-completions endpoint."""

    def __init__(self, transport: Transport | None = None, timeout: float = 60.0) -> None:
        self.transport = transport or urllib_transport
        self.timeout = timeout
        # A custom transport (demo mode, tests, your own HTTP stack)
        # handles auth itself, so no env key is required. This is what
        # makes `--demo` work with no API key at all.
        self._require_key = transport is None

    def complete(
        self,
        ref: ModelRef,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Send one chat completion; returns a normalized response dict:

        ``{"content": str, "tool_calls": [{"id", "name", "arguments"}],
        "usage": {"prompt_tokens", "completion_tokens"}}``
        """
        preset = ref.preset
        headers: dict[str, str] = {}
        if preset.api_key_env:
            api_key = os.environ.get(preset.api_key_env, "").strip()
            if not api_key and self._require_key:
                # Retryable so the router can try the next fallback,
                # which may have its key set.
                raise ProviderError(
                    f"{preset.api_key_env} is not set, so provider "
                    f"'{preset.name}' cannot be used. {preset.signup_hint}",
                    retryable=True,
                    provider=preset.name,
                )
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
        if preset.name == "openrouter":
            headers["X-Title"] = "BotEmber"

        payload: dict[str, Any] = {"model": ref.model, "messages": messages}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        status, data = self.transport(
            f"{preset.base_url}/chat/completions", headers, payload, self.timeout
        )
        if status != 200:
            message = ""
            if isinstance(data, dict):
                error = data.get("error") or {}
                if isinstance(error, dict):
                    message = str(error.get("message") or "")
                elif isinstance(error, str):
                    message = error
            retryable = status == 429 or status >= 500
            raise ProviderError(
                redact(
                    f"Provider '{preset.name}' returned HTTP {status}"
                    + (f": {message}" if message else "")
                ),
                status=status,
                retryable=retryable,
                provider=preset.name,
            )
        return _normalize(data, preset.name)


def _normalize(data: dict[str, Any], provider: str) -> dict[str, Any]:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(
            f"Provider '{provider}' returned an unexpected response shape.",
            retryable=True,
            provider=provider,
        ) from exc
    tool_calls = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        tool_calls.append(
            {
                "id": call.get("id") or f"call_{len(tool_calls)}",
                "name": function.get("name") or "",
                "arguments": function.get("arguments", "{}"),
            }
        )
    usage = data.get("usage") or {}
    return {
        "content": message.get("content") or "",
        "tool_calls": tool_calls,
        "usage": {
            "prompt_tokens": int(usage.get("prompt_tokens") or 0),
            "completion_tokens": int(usage.get("completion_tokens") or 0),
        },
    }
