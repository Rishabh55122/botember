# 🔥 BotEmber

**Spark your first AI bot.** Turn any Python function into an AI tool, and any bot into a CLI/web app, in a few lines. Free-model-first, **zero dependencies**.

```python
from botember import Bot, tool

@tool
def get_order_status(order_id: str) -> str:
    """Check delivery status of an order."""
    return "Out for delivery, arriving today."

bot = Bot(model="openrouter/free", tools=[get_order_status])
print(bot.chat("Where is order 123?"))
```

That's it. The `@tool` decorator reads your type hints and docstring to build the tool schema. The bot decides when to call it.

## Install

```bash
pip install botember
```

Python 3.10+. No other dependencies — BotEmber is pure standard library.

## Try it without an API key (demo mode)

Every example runs offline with a built-in fake provider, so you can prove it works before signing up anywhere:

```powershell
# Windows PowerShell
python examples\order_bot.py --demo
botember chat --demo
botember doctor
```

```bash
# macOS / Linux
python examples/order_bot.py --demo
botember chat --demo
botember doctor
```

Expected demo output:

```
You: Where is order 123?
Bot: Your order 123 update: Out for delivery, arriving today by 7 PM.
(demo mode, answered by openrouter:openrouter/free, tools used: ['get_order_status'])
```

## Go live with a free model

1. Get a free key from [OpenRouter](https://openrouter.ai/keys).
2. Set it as an environment variable (keys are read from the environment only — never stored or logged):

```powershell
# Windows PowerShell
$env:OPENROUTER_API_KEY = "your-key"
python examples\order_bot.py
```

```bash
# macOS / Linux
export OPENROUTER_API_KEY="your-key"
python examples/order_bot.py
```

3. Check your setup any time with `botember doctor` (add `--online` to ping providers).

## Providers and fallback routing

BotEmber speaks to any OpenAI-compatible API. Use `provider:model`, or a bare preset name for its default model:

| Preset | Example | API key env var | Notes |
|---|---|---|---|
| `openrouter` | `openrouter/free` | `OPENROUTER_API_KEY` | Free models via the router alias — the default |
| `groq` | `groq` | `GROQ_API_KEY` | Fast inference, generous free tier |
| `gemini` | `gemini` | `GEMINI_API_KEY` | Google AI Studio key |
| `openai` | `openai:gpt-4o-mini` | `OPENAI_API_KEY` | Paid |
| `ollama` | `ollama` | — (none) | Local models, `http://localhost:11434` |

Add fallbacks and BotEmber switches automatically on rate limits (429), server errors, timeouts, or a missing key — and tells you which model answered (`bot.last_trace["model"]`):

```python
bot = Bot(
    model="openrouter/free",
    fallbacks=["groq", "gemini"],
    tools=[get_order_status],
    memory="sqlite",          # or "memory" / None
    max_cost_per_day=0.50,    # USD budget guardrail (estimated)
)
bot.chat("Where is order 123?")   # Python API
bot.cli()                          # terminal chat
bot.serve()                        # web chat + POST /chat on http://127.0.0.1:8765
```

> **Honest note on models:** providers retire and rename models often, so default model ids are conveniences, not guarantees — override any time with `provider:model`. The automated test suite uses a mocked provider (no keys in CI). Live-tested on 20 Dec 2026: `openrouter/free` on Google Colab — the bot called the `get_order_status` tool correctly for two orders, cost $0. Other providers' defaults are not live-tested yet. If a default stops working, pick a current model id from the provider and pass it explicitly; `botember doctor` shows what you're configured with.

## Tools

```python
from typing import Literal, Optional

@tool
def book_table(name: str, guests: int, seating: Literal["indoor", "outdoor"] = "indoor",
               note: Optional[str] = None) -> str:
    """Book a restaurant table.

    Args:
        name: Guest name.
        guests: How many people.
    """
    ...
```

- Supported types: `str`, `int`, `float`, `bool`, `list[T]`, `dict[str, T]`, `Optional[T]`, `Literal[...]`, `Enum`, `Any`. Sync and async functions both work.
- Bad arguments don't crash your bot: a friendly validation error goes back to the model so it can fix its own call.
- Malformed JSON from free models is repaired where possible (code fences, trailing commas, single quotes, unquoted keys).
- Dangerous tools ask a human first:

```python
@tool(needs_approval=True)
def refund(order_id: str, amount: float) -> str:
    """Refund a customer. A human approves before this runs."""
    ...
```

Approval defaults to a terminal prompt; pass `approval_callback=lambda name, args: ...` to `Bot` for your own UI.

## Guardrails

- **Daily cost cap** — `max_cost_per_day` with a persisted estimate ledger in `~/.botember/`. Free/unknown models estimate to $0; it's a budget guardrail, not billing.
- **Loop limits** — `max_steps` (default 8) model round-trips and `max_tool_calls` (default 16) per reply.
- **Approval** for `needs_approval` tools (above).
- **Secret redaction** — anything key-shaped is masked in traces, logs and errors. Keys come from environment variables only.
- **Trace** — after each chat, `bot.last_trace` shows the model that answered, tools run, fallback attempts, tokens and estimated cost.
- **Memory** — `memory="sqlite"` (survives restarts), `"memory"`, or `None`; per-`session_id`, last-N trimming.

## CLI

```bash
botember init my-bot     # scaffold a bot project
botember chat            # terminal chat (--demo for offline)
botember doctor          # check keys/setup (--online to ping providers)
botember --version
```

## Examples

| Example | What it shows |
|---|---|
| `examples/order_bot.py` | Order-status tool + approval-gated refund |
| `examples/excel_sales_bot.py` | Chat with sales CSV data (Excel → Save As CSV; stdlib only, no pandas) |
| `examples/hinglish_shop_bot.py` | Hinglish kirana-shop FAQ bot with price lookup |

All three support `--demo` (no key) and live mode (key set).

## Roadmap

- **v0.2** — Telegram adapter, streaming responses
- **v0.3** — RAG / document chat (`bot.add_docs("faq.pdf")`)
- Later, only if users ask: WhatsApp adapter, multi-agent, visual builder

Not in scope, on purpose: another LangChain. BotEmber stays small enough to read in an afternoon.

## Development

```bash
pip install -e ".[dev]"
python -m pytest -q   # mocked provider — no API key or network needed
```

CI runs the suite on Ubuntu + Windows, Python 3.10–3.13.

## License

MIT © Rishabh. See [LICENSE](LICENSE).
