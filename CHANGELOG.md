# Changelog

All notable changes to BotEmber are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-20

First release. 🔥

### Added
- `@tool` decorator: JSON schema auto-generated from type hints + docstring
  (`str`, `int`, `float`, `bool`, `list[T]`, `dict[str, T]`, `Optional`,
  `Literal`, `Enum`). Sync and async functions. Friendly argument-validation
  errors are fed back to the model so it can self-correct.
- `@tool(needs_approval=True)` with a human approval callback
  (terminal prompt by default) for dangerous tools.
- `Bot` class with `.chat()` (plus `last_trace`: model used, tools run,
  tokens, estimated cost), `.cli()` terminal chat and `.serve()` localhost
  web chat + `POST /chat` JSON API (stdlib only).
- Provider presets over one OpenAI-compatible client: OpenRouter, Groq,
  Gemini, OpenAI, Ollama. Keys from environment variables only, never
  stored or logged; secrets redacted in traces/errors.
- FreeModel Router: ordered fallback on 429/5xx/timeout/connection error
  or missing key, with JSON repair for malformed tool-call arguments.
- Memory: in-memory and SQLite backends, `session_id` based, last-N trimming.
- Guardrails: daily cost cap (persisted estimate ledger), max tool calls
  per reply, max agent steps.
- CLI: `botember init`, `botember chat`, `botember doctor`, `--version`.
- Offline demo mode (`ScriptedTransport`) so examples run with no API key.
- Three examples: order-status bot, CSV/Excel sales bot, Hinglish shop bot.
- **Zero runtime dependencies** — Python 3.10+ standard library only.

### Notes
- No provider model has been live-tested by the automated test suite
  (tests use a mocked transport; no keys in CI). Default model ids are
  configurable via `provider:model` because providers retire models.
