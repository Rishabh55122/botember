import pytest

from botember import Bot, BotEmberError, ConfigurationError, text_response
from botember.providers import parse_model
from botember.router import parse_tool_arguments


class FlakyTransport:
    """Returns queued (status, body) per URL host, records calls."""

    def __init__(self, script):
        self.script = script  # list of (status, body) consumed in order
        self.urls = []

    def __call__(self, url, headers, payload, timeout):
        self.urls.append(url)
        status, body = self.script.pop(0)
        if isinstance(body, Exception):
            raise body
        return status, body


def ok_body(text="fallback worked"):
    return {"choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 5}}


def test_parse_model_forms():
    assert parse_model("openrouter/free").key == "openrouter:openrouter/free"
    assert parse_model("groq").provider == "groq"
    assert parse_model("groq:my-model").model == "my-model"
    assert parse_model("meta-llama/llama-3.3-70b:free").provider == "openrouter"
    assert parse_model("ollama").model  # has a default
    with pytest.raises(ConfigurationError, match="Unknown provider"):
        parse_model("nope:model")
    with pytest.raises(ConfigurationError):
        parse_model("just-a-name")


def test_fallback_on_429(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    transport = FlakyTransport([
        (429, {"error": {"message": "rate limited"}}),
        (200, ok_body()),
    ])
    bot = Bot(model="openrouter/free", fallbacks=["groq"], memory=None,
              transport=transport)
    assert bot.chat("hi") == "fallback worked"
    assert bot.last_trace["provider"] == "groq"
    attempts = bot.last_trace["attempts"]
    assert attempts[0]["ok"] is False and "429" in attempts[0]["error"]
    assert attempts[1]["ok"] is True


def test_fallback_on_500(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    transport = FlakyTransport([(503, {"error": {"message": "down"}}),
                                (503, {"error": {"message": "down"}}),
                                (200, ok_body("gemini answered"))])
    bot = Bot(model="openrouter/free", fallbacks=["groq", "gemini"],
              memory=None, transport=transport)
    assert bot.chat("hi") == "gemini answered"
    assert bot.last_trace["provider"] == "gemini"
    assert [a["ok"] for a in bot.last_trace["attempts"]] == [False, False, True]


def test_missing_key_is_retryable_for_real_transport(monkeypatch):
    """With the real HTTP transport, a missing key must not crash the
    chain — it is retryable so fallbacks with keys can answer."""
    from botember import ProviderError
    from botember.providers import ProviderClient, parse_model

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    client = ProviderClient()  # real transport
    with pytest.raises(ProviderError, match="OPENROUTER_API_KEY is not set") as exc:
        client.complete(parse_model("openrouter/free"),
                        [{"role": "user", "content": "hi"}])
    assert exc.value.retryable is True


def test_non_retryable_error_raises_immediately(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")
    transport = FlakyTransport([(400, {"error": {"message": "bad request"}})])
    bot = Bot(model="openrouter/free", fallbacks=["groq"], memory=None,
              transport=transport)
    with pytest.raises(Exception, match="HTTP 400"):
        bot.chat("hi")
    assert len(transport.urls) == 1  # no fallback attempted


def test_all_models_fail_summary(monkeypatch):
    transport = FlakyTransport([(429, {"error": {"message": "slow down"}})])
    bot = Bot(model="openrouter/free", memory=None, transport=transport)
    with pytest.raises(BotEmberError, match="All models failed"):
        bot.chat("hi")


def test_parse_tool_arguments_repairs():
    assert parse_tool_arguments('{"a": 1}') == {"a": 1}
    assert parse_tool_arguments({"a": 1}) == {"a": 1}
    assert parse_tool_arguments("") == {}
    assert parse_tool_arguments('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_tool_arguments('Sure! {"a": 1} hope that helps') == {"a": 1}
    assert parse_tool_arguments('{"a": 1,}') == {"a": 1}
    assert parse_tool_arguments("{'a': 'x'}") == {"a": "x"}
    assert parse_tool_arguments("{a: 1}") == {"a": 1}
    with pytest.raises(ValueError, match="Could not parse"):
        parse_tool_arguments("not json at all")
