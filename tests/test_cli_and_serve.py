import json
import threading
import urllib.request

import pytest

from botember import Bot, ScriptedTransport, text_response
from botember.cli import main
from botember.serve import make_server


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "botember 0.1.0" in capsys.readouterr().out


def test_cli_doctor_offline(capsys, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "doctor" in out
    assert "OPENROUTER_API_KEY not set" in out
    assert "botember chat --demo" in out
    assert "test-key" not in out  # never prints key values


def test_cli_doctor_shows_key_set_without_value(capsys):
    assert main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "OPENROUTER_API_KEY is set" in out
    assert "test-key-not-real" not in out


def test_cli_chat_demo(capsys):
    assert main(["chat", "--demo"]) == 0
    assert "Demo mode" in capsys.readouterr().out


def test_cli_init_scaffold(tmp_path, capsys):
    target = tmp_path / "my-bot"
    assert main(["init", str(target)]) == 0
    assert (target / "bot.py").exists()
    assert (target / ".env.example").exists()
    assert "from botember import Bot, tool" in (target / "bot.py").read_text()
    # Refuses to overwrite without --force.
    assert main(["init", str(target)]) == 1
    assert main(["init", str(target), "--force"]) == 0


def _serve_in_thread(bot):
    server = make_server(bot, host="127.0.0.1", port=0)  # ephemeral port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def test_serve_chat_endpoint():
    bot = Bot(model="openrouter/free", memory=None,
              transport=ScriptedTransport([text_response("web hello")]))
    server, port = _serve_in_thread(bot)
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/chat",
            data=json.dumps({"message": "hi"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            data = json.loads(response.read())
        assert data["reply"] == "web hello"
        assert data["model"] == "openrouter:openrouter/free"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            assert json.loads(r.read())["status"] == "ok"
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            assert b"BotEmber" in r.read()
    finally:
        server.shutdown()
        server.server_close()


def test_serve_rejects_empty_message():
    bot = Bot(model="openrouter/free", memory=None,
              transport=ScriptedTransport([text_response("x")]))
    server, port = _serve_in_thread(bot)
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{port}/chat",
            data=json.dumps({}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request, timeout=5)
        assert exc.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
