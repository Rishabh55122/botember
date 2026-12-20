"""Conversation memory: in-memory and SQLite backends.

Only user/assistant text turns are stored (tool-call plumbing is not),
keyed by ``session_id``, trimmed to the last N messages. All paths go
through :class:`pathlib.Path`, so they behave correctly on Windows.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Protocol

from .errors import ConfigurationError
from .guardrails import default_data_dir

Message = dict[str, str]


class MemoryBackend(Protocol):
    """Interface every memory backend implements."""

    def load(self, session_id: str, limit: int) -> list[Message]:
        """Return up to ``limit`` most recent messages, oldest first."""
        ...

    def save(self, session_id: str, messages: list[Message]) -> None:
        """Append messages to a session."""
        ...

    def clear(self, session_id: str) -> None:
        """Forget one session."""
        ...


class InMemory:
    """Dict-backed memory; lost when the process exits."""

    def __init__(self) -> None:
        self._sessions: dict[str, list[Message]] = {}
        self._lock = threading.Lock()

    def load(self, session_id: str, limit: int) -> list[Message]:
        with self._lock:
            return list(self._sessions.get(session_id, []))[-limit:]

    def save(self, session_id: str, messages: list[Message]) -> None:
        with self._lock:
            self._sessions.setdefault(session_id, []).extend(messages)

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)


class SQLiteMemory:
    """SQLite-backed memory; survives restarts. Default file:
    ``~/.botember/memory.db`` (override with ``memory_path=`` or the
    ``BOTEMBER_HOME`` environment variable)."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_data_dir() / "memory.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_session "
                "ON messages(session_id, id)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.path))

    def load(self, session_id: str, limit: int) -> list[Message]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE session_id = ? "
                "ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        return [{"role": role, "content": content} for role, content in reversed(rows)]

    def save(self, session_id: str, messages: list[Message]) -> None:
        if not messages:
            return
        with self._lock, self._connect() as conn:
            conn.executemany(
                "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                [(session_id, m["role"], m["content"]) for m in messages],
            )

    def clear(self, session_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))


def make_memory(
    spec: str | MemoryBackend | None,
    path: str | Path | None = None,
) -> MemoryBackend | None:
    """Build a backend from ``"sqlite"`` / ``"memory"`` / ``None``.

    A ready-made backend object is passed through unchanged.
    """
    if spec is None:
        return None
    if not isinstance(spec, str):
        return spec
    lowered = spec.strip().lower()
    if lowered in {"memory", "in-memory", "inmemory", "ram"}:
        return InMemory()
    if lowered in {"sqlite", "db", "file"}:
        return SQLiteMemory(path)
    if lowered in {"none", "off", ""}:
        return None
    raise ConfigurationError(
        f"Unknown memory backend '{spec}'. Use 'sqlite', 'memory' or None."
    )
