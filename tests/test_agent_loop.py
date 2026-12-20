import pytest

from botember import (
    Bot,
    BotEmberError,
    ScriptedTransport,
    last_tool_result,
    text_response,
    tool,
    tool_call_response,
)


@tool
def get_order_status(order_id: str) -> str:
    """Check delivery status of an order."""
    return f"Order {order_id}: out for delivery."


def make_bot(responses, **kwargs):
    kwargs.setdefault("memory", None)
    return Bot(model="openrouter/free", tools=[get_order_status],
               transport=ScriptedTransport(responses), **kwargs)


def test_demo_transport_needs_no_api_key(monkeypatch):
    """Regression: --demo must work with no key set at all."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    bot = make_bot([text_response("demo works")])
    assert bot.chat("hi") == "demo works"


def test_plain_answer_no_tools():
    bot = make_bot([text_response("Hello!")])
    assert bot.chat("hi") == "Hello!"
    assert bot.last_trace["model"] == "openrouter:openrouter/free"
    assert bot.last_trace["tools"] == []


def test_tool_call_then_final_answer():
    bot = make_bot([
        tool_call_response("get_order_status", {"order_id": "123"}),
        lambda msgs: text_response(f"Update: {last_tool_result(msgs)}"),
    ])
    reply = bot.chat("Where is order 123?")
    assert reply == "Update: Order 123: out for delivery."
    trace = bot.last_trace
    assert trace["steps"] == 2
    assert trace["tools"][0]["name"] == "get_order_status"
    assert trace["tools"][0]["arguments"] == {"order_id": "123"}
    assert trace["usage"]["prompt_tokens"] == 20


def test_validation_error_fed_back_and_model_recovers():
    bot = make_bot([
        tool_call_response("get_order_status", {}),  # missing order_id
        tool_call_response("get_order_status", {"order_id": "124"}),
        text_response("Done"),
    ])
    assert bot.chat("status?") == "Done"
    first_result = bot.last_trace["tools"][0]["result"]
    assert "Missing required argument 'order_id'" in first_result


def test_unknown_tool_error_fed_back():
    bot = make_bot([
        tool_call_response("fly_to_moon", {}),
        text_response("Sorry, cannot."),
    ])
    assert bot.chat("go") == "Sorry, cannot."
    assert "unknown tool 'fly_to_moon'" in bot.last_trace["tools"][0]["result"]


def test_tool_exception_fed_back_not_fatal():
    @tool
    def boom() -> str:
        """Always fails."""
        raise RuntimeError("kaput")

    bot = Bot(model="openrouter/free", tools=[boom], memory=None,
              transport=ScriptedTransport([
                  tool_call_response("boom", {}),
                  text_response("Recovered"),
              ]))
    assert bot.chat("go") == "Recovered"
    assert "kaput" in bot.last_trace["tools"][0]["result"]


def test_malformed_json_arguments_repaired():
    bot = make_bot([
        tool_call_response("get_order_status", "{order_id: '123',}"),
        text_response("ok"),
    ])
    assert bot.chat("status") == "ok"
    assert bot.last_trace["tools"][0]["arguments"] == {"order_id": "123"}


def test_max_steps_guardrail():
    bot = make_bot(
        [tool_call_response("get_order_status", {"order_id": "1"})] * 3,
        max_steps=3,
    )
    with pytest.raises(BotEmberError, match="max_steps=3"):
        bot.chat("loop forever")


def test_max_tool_calls_guardrail():
    bot = make_bot(
        [
            tool_call_response("get_order_status", {"order_id": "1"}),
            tool_call_response("get_order_status", {"order_id": "2"}),
            text_response("final"),
        ],
        max_tool_calls=1,
    )
    assert bot.chat("two calls") == "final"
    assert "tool-call limit reached" in bot.last_trace["tools"][1]["result"]


def test_empty_message_rejected():
    bot = make_bot([text_response("x")])
    with pytest.raises(BotEmberError, match="non-empty"):
        bot.chat("   ")


def test_non_tool_in_tools_rejected():
    def plain(x: str) -> str:
        return x

    with pytest.raises(BotEmberError, match="@tool"):
        Bot(tools=[plain], memory=None,
            transport=ScriptedTransport([text_response("x")]))
