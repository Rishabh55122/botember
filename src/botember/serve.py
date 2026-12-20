"""``bot.serve()``: a tiny zero-dependency web chat + JSON API.

Built on :mod:`http.server`. Binds to localhost by default — put a real
reverse proxy in front of it before exposing it to the internet.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

from .errors import BotEmberError, CostCapExceeded
from .guardrails import redact

if TYPE_CHECKING:  # pragma: no cover
    from .bot import Bot

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BotEmber chat</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 0; background: #1a120b; color: #f5e9dc; }
  main { max-width: 680px; margin: 0 auto; padding: 24px 16px; }
  h1 { font-size: 20px; } h1 span { color: #ff9a3c; }
  #log { display: flex; flex-direction: column; gap: 10px; margin: 16px 0; }
  .msg { padding: 10px 14px; border-radius: 12px; white-space: pre-wrap; max-width: 85%; }
  .user { background: #ff9a3c; color: #1a120b; align-self: flex-end; }
  .bot { background: #2c1e12; align-self: flex-start; }
  form { display: flex; gap: 8px; }
  input { flex: 1; padding: 12px; border-radius: 10px; border: 1px solid #4a3421;
          background: #241710; color: inherit; font-size: 16px; }
  button { padding: 12px 18px; border: 0; border-radius: 10px; background: #ff9a3c;
           color: #1a120b; font-weight: 600; cursor: pointer; }
</style>
</head>
<body>
<main>
  <h1>🔥 <span>BotEmber</span> chat</h1>
  <div id="log"></div>
  <form id="form">
    <input id="input" placeholder="Type a message…" autocomplete="off" autofocus>
    <button type="submit">Send</button>
  </form>
</main>
<script>
const log = document.getElementById('log');
const form = document.getElementById('form');
const input = document.getElementById('input');
function add(text, cls) {
  const div = document.createElement('div');
  div.className = 'msg ' + cls;
  div.textContent = text;
  log.appendChild(div);
  window.scrollTo(0, document.body.scrollHeight);
}
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  input.value = '';
  add(message, 'user');
  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({message})
    });
    const data = await res.json();
    add(data.reply || data.error || 'Something went wrong.', 'bot');
  } catch (err) {
    add('Network error: ' + err.message, 'bot');
  }
});
</script>
</body>
</html>
"""


def make_server(bot: "Bot", host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Create (but do not start) the HTTP server for ``bot``."""

    class Handler(BaseHTTPRequestHandler):
        server_version = "BotEmber/0.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # keep the terminal clean; never log message contents

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path in {"/", "/index.html"}:
                body = _PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/health":
                self._send_json(200, {"status": "ok", "service": "botember"})
            else:
                self._send_json(404, {"error": "Not found. Try GET / or POST /chat."})

        def do_POST(self) -> None:
            if self.path != "/chat":
                self._send_json(404, {"error": "Not found. POST to /chat."})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, TypeError):
                self._send_json(400, {"error": "Request body must be JSON."})
                return
            message = str(data.get("message") or "").strip()
            if not message:
                self._send_json(400, {"error": "Field 'message' is required."})
                return
            session_id = str(data.get("session_id") or "web")
            try:
                reply = bot.chat(message, session_id=session_id)
            except CostCapExceeded as exc:
                self._send_json(429, {"error": redact(str(exc))})
                return
            except BotEmberError as exc:
                self._send_json(502, {"error": redact(str(exc))})
                return
            trace = bot.last_trace or {}
            self._send_json(
                200,
                {
                    "reply": reply,
                    "model": trace.get("model"),
                    "tools_used": [t["name"] for t in trace.get("tools", [])],
                },
            )

    return ThreadingHTTPServer((host, port), Handler)


def serve_bot(bot: "Bot", host: str = "127.0.0.1", port: int = 8765) -> None:
    """Serve ``bot`` until Ctrl+C. Localhost by default."""
    server = make_server(bot, host=host, port=port)
    print(f"🔥 BotEmber serving at http://{host}:{port}  (Ctrl+C to stop)")
    print(f'   API: POST http://{host}:{port}/chat  {{"message": "hello"}}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
