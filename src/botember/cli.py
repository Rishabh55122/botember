"""The ``botember`` command-line interface: init / chat / doctor."""

from __future__ import annotations

import argparse
import os
import platform
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .bot import Bot
from .errors import BotEmberError
from .guardrails import default_data_dir, redact
from .mock import ScriptedTransport, text_response
from .providers import PRESETS

_BOT_PY = '''"""My BotEmber bot. Run: python bot.py  (or: python bot.py --serve)"""

import sys

from botember import Bot, tool


@tool
def get_order_status(order_id: str) -> str:
    """Check delivery status of an order."""
    # TODO: replace with your database / API lookup.
    return f"Order {order_id}: out for delivery, arriving today."


bot = Bot(
    model="openrouter/free",          # free models first
    fallbacks=["groq", "gemini"],     # used if the first is rate-limited
    tools=[get_order_status],
    memory="sqlite",
    max_cost_per_day=0.50,            # USD budget guardrail
)

if __name__ == "__main__":
    if "--serve" in sys.argv:
        bot.serve()                   # web chat at http://127.0.0.1:8765
    else:
        bot.cli()                     # terminal chat
'''

_ENV_EXAMPLE = """# Copy the keys you have into your environment (never commit real keys).
# Windows PowerShell:  $env:OPENROUTER_API_KEY = "your-key"
# macOS/Linux bash:    export OPENROUTER_API_KEY="your-key"
OPENROUTER_API_KEY=
GROQ_API_KEY=
GEMINI_API_KEY=
OPENAI_API_KEY=
"""

_README = """# My BotEmber bot

1. Install: `pip install botember`
2. Set a free API key (see `.env.example`), e.g. from https://openrouter.ai/keys
3. Check setup: `botember doctor`
4. Chat in terminal: `python bot.py`
5. Or web chat: `python bot.py --serve` → http://127.0.0.1:8765
"""


def _cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.directory).expanduser()
    files = {
        "bot.py": _BOT_PY,
        ".env.example": _ENV_EXAMPLE,
        "README.md": _README,
        ".gitignore": ".env\n__pycache__/\n*.db\n",
    }
    existing = [name for name in files if (target / name).exists()]
    if existing and not args.force:
        print(
            f"Refusing to overwrite existing file(s) in {target}: "
            + ", ".join(existing)
            + ". Re-run with --force to overwrite."
        )
        return 1
    target.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (target / name).write_text(content, encoding="utf-8")
        print(f"  created {target / name}")
    print("\nNext steps:")
    print("  1. Get a free key: https://openrouter.ai/keys")
    print('  2. PowerShell:  $env:OPENROUTER_API_KEY = "your-key"')
    print('     bash:        export OPENROUTER_API_KEY="your-key"')
    print("  3. botember doctor")
    print(f"  4. python {target / 'bot.py'}")
    return 0


def _cmd_chat(args: argparse.Namespace) -> int:
    if args.demo:
        transport = ScriptedTransport(
            [
                text_response(
                    "Demo mode: this reply came from BotEmber's built-in "
                    "fake provider — no API key or network needed. Set "
                    "OPENROUTER_API_KEY and run `botember chat` for a real model."
                )
            ]
        )
        bot = Bot(model="openrouter/free", memory=None, transport=transport)
        print(bot.chat("hello"))
        return 0
    fallbacks = [f.strip() for f in args.fallbacks.split(",") if f.strip()]
    bot = Bot(model=args.model, fallbacks=fallbacks, memory="sqlite")
    bot.cli()
    return 0


def _check_provider_online(name: str) -> str:
    preset = PRESETS[name]
    request = urllib.request.Request(f"{preset.base_url}/models", method="GET")
    if preset.api_key_env:
        key = os.environ.get(preset.api_key_env, "").strip()
        if key:
            request.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return f"reachable (HTTP {response.status})"
    except urllib.error.HTTPError as exc:
        return f"reachable (HTTP {exc.code})"
    except Exception as exc:  # offline-safe: report, never crash doctor
        return f"not reachable ({redact(str(exc))[:80]})"


def _cmd_doctor(args: argparse.Namespace) -> int:
    print(f"BotEmber {__version__} doctor")
    print(f"  Python:      {platform.python_version()} ({sys.executable})")
    print(f"  Platform:    {platform.system()} {platform.machine()}")
    data_dir = default_data_dir()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        writable = os.access(data_dir, os.W_OK)
    except OSError:
        writable = False
    print(f"  Data dir:    {data_dir} ({'writable' if writable else 'NOT writable'})")
    print("\nProviders (keys are read from environment variables only):")
    any_key = False
    for name, preset in PRESETS.items():
        if preset.api_key_env is None:
            status = "no key needed (local)"
        elif os.environ.get(preset.api_key_env, "").strip():
            status = f"{preset.api_key_env} is set ✓"
            any_key = True
        else:
            status = f"{preset.api_key_env} not set — {preset.signup_hint}"
        line = f"  {name:<11} default model: {preset.default_model:<28} {status}"
        print(line)
        if args.online:
            print(f"  {'':<11} online check: {_check_provider_online(name)}")
    print()
    if any_key:
        print("Ready. Try:  botember chat")
    else:
        print("No API key set yet. You can still try everything offline:")
        print("  botember chat --demo")
        print("For a real model, get a free OpenRouter key and set it:")
        print('  PowerShell:  $env:OPENROUTER_API_KEY = "your-key"')
        print('  bash:        export OPENROUTER_API_KEY="your-key"')
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="botember",
        description="BotEmber — spark your first AI bot. "
        "Turn Python functions into AI tools, free-model-first.",
    )
    parser.add_argument("--version", action="version", version=f"botember {__version__}")
    sub = parser.add_subparsers(dest="command")

    init_parser = sub.add_parser("init", help="Scaffold a new bot project")
    init_parser.add_argument("directory", nargs="?", default="my-bot",
                             help="Directory to create (default: my-bot)")
    init_parser.add_argument("--force", action="store_true",
                             help="Overwrite existing files")

    chat_parser = sub.add_parser("chat", help="Chat with a plain bot in the terminal")
    chat_parser.add_argument("--model", default="openrouter/free",
                             help="provider:model or preset name")
    chat_parser.add_argument("--fallbacks", default="groq,gemini",
                             help="Comma-separated fallback models")
    chat_parser.add_argument("--demo", action="store_true",
                             help="Offline demo reply, no API key needed")

    doctor_parser = sub.add_parser("doctor", help="Check keys and setup")
    doctor_parser.add_argument("--online", action="store_true",
                               help="Also ping each provider (needs network)")

    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            return _cmd_init(args)
        if args.command == "chat":
            return _cmd_chat(args)
        if args.command == "doctor":
            return _cmd_doctor(args)
    except BotEmberError as exc:
        print(f"Error: {redact(str(exc))}", file=sys.stderr)
        return 1
    parser.print_help()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
