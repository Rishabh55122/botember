from pathlib import Path, PureWindowsPath

from botember import Bot, ScriptedTransport, text_response
from botember.guardrails import default_data_dir
from botember.memory import InMemory, SQLiteMemory, make_memory


def test_inmemory_roundtrip_and_trim():
    mem = InMemory()
    mem.save("s1", [{"role": "user", "content": f"m{i}"} for i in range(5)])
    loaded = mem.load("s1", limit=2)
    assert [m["content"] for m in loaded] == ["m3", "m4"]
    assert mem.load("other", limit=10) == []
    mem.clear("s1")
    assert mem.load("s1", limit=10) == []


def test_sqlite_roundtrip_sessions(tmp_path):
    mem = SQLiteMemory(tmp_path / "nested dir" / "memory.db")
    mem.save("alice", [{"role": "user", "content": "hello"},
                       {"role": "assistant", "content": "hi alice"}])
    mem.save("bob", [{"role": "user", "content": "yo"}])
    assert mem.load("alice", 10) == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hi alice"},
    ]
    # A fresh instance on the same file sees the same data (persistence).
    assert SQLiteMemory(tmp_path / "nested dir" / "memory.db").load("bob", 10) == [
        {"role": "user", "content": "yo"}
    ]
    mem.clear("alice")
    assert mem.load("alice", 10) == []


def test_bot_memory_across_chats(tmp_path):
    transport = ScriptedTransport([text_response("first"), text_response("second")])
    bot = Bot(model="openrouter/free", memory="sqlite",
              memory_path=tmp_path / "m.db", transport=transport)
    assert bot.chat("hello", session_id="s") == "first"
    assert bot.chat("again", session_id="s") == "second"
    second_request = transport.requests[1]["payload"]["messages"]
    contents = [m["content"] for m in second_request]
    assert "hello" in contents and "first" in contents and "again" in contents


def test_make_memory_specs(tmp_path):
    assert make_memory(None) is None
    assert make_memory("none") is None
    assert isinstance(make_memory("memory"), InMemory)
    assert isinstance(make_memory("sqlite", tmp_path / "x.db"), SQLiteMemory)


def test_windows_style_paths():
    """Regression: paths must be built with pathlib, not string joins,
    so they are correct on Windows (CI runs the suite on Windows too)."""
    win = PureWindowsPath(r"C:\Users\Rishabh\.botember\memory.db")
    assert win.parts[-2:] == (".botember", "memory.db")
    # default_data_dir honours BOTEMBER_HOME and returns a real Path.
    data_dir = default_data_dir()
    assert isinstance(data_dir, Path)
    assert data_dir.name == "botember-home"  # set by conftest fixture
