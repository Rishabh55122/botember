# Contributing to BotEmber

Thanks for helping spark better bots! 🔥

## Setup

```bash
git clone https://github.com/Rishabh55122/botember
cd botember
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q
```

Tests use a mocked provider — no API key or network needed.

## Ground rules

- **Zero runtime dependencies.** Core code uses only the standard library.
  New dependencies need a very good reason and an issue first.
- **Beginner-first API.** If a feature needs a paragraph to explain,
  simplify it. Say no to scope creep; roadmap items live in the README.
- **No fabricated claims.** Only list models/providers actually tested
  live, and say how they were tested.
- **Keys from environment only.** Never log, store or commit API keys.
- Add tests for new behaviour, and keep Windows working (use `pathlib`,
  no POSIX-only assumptions). CI runs Ubuntu + Windows, Python 3.10–3.13.

## Pull requests

Small, focused PRs are easiest to review. Describe what changed, why,
and how you tested it. Update `CHANGELOG.md` under "Unreleased".
