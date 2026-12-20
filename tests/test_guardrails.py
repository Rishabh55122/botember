import pytest

from botember import (
    Bot,
    CostCapExceeded,
    ScriptedTransport,
    text_response,
    tool,
    tool_call_response,
)
from botember.guardrails import CostTracker, estimate_cost, redact


@tool(needs_approval=True)
def refund(order_id: str, amount: float) -> str:
    """Refund a customer."""
    return f"refunded {amount} for {order_id}"


def test_approval_denied_blocks_tool_and_informs_model():
    bot = Bot(model="openrouter/free", tools=[refund], memory=None,
              approval_callback=lambda name, args: False,
              transport=ScriptedTransport([
                  tool_call_response("refund", {"order_id": "1", "amount": 10}),
                  text_response("I cannot refund without approval."),
              ]))
    assert bot.chat("refund me") == "I cannot refund without approval."
    entry = bot.last_trace["tools"][0]
    assert entry["approved"] is False
    assert "denied approval" in entry["result"]


def test_approval_granted_runs_tool():
    seen = {}

    def approve(name, args):
        seen.update(name=name, args=args)
        return True

    bot = Bot(model="openrouter/free", tools=[refund], memory=None,
              approval_callback=approve,
              transport=ScriptedTransport([
                  tool_call_response("refund", {"order_id": "1", "amount": 10}),
                  text_response("done"),
              ]))
    assert bot.chat("refund") == "done"
    assert seen == {"name": "refund", "args": {"order_id": "1", "amount": 10}}
    assert bot.last_trace["tools"][0]["result"] == "refunded 10.0 for 1"


def test_cost_cap_blocks_before_call(tmp_path):
    tracker_path = tmp_path / "cost.json"
    CostTracker(tracker_path).add(0.60)
    bot = Bot(model="openrouter/free", memory=None, max_cost_per_day=0.50,
              cost_path=tracker_path,
              transport=ScriptedTransport([text_response("never reached")]))
    with pytest.raises(CostCapExceeded, match="Daily cost cap reached"):
        bot.chat("hi")


def test_cost_tracker_persists(tmp_path):
    path = tmp_path / "sub" / "cost.json"
    tracker = CostTracker(path)
    assert tracker.spent_today() == 0.0
    tracker.add(0.25)
    tracker.add(0.10)
    assert CostTracker(path).spent_today() == pytest.approx(0.35)


def test_estimate_cost_free_and_unknown_are_zero():
    assert estimate_cost("openrouter:openrouter/free", 1000, 1000) == 0.0
    assert estimate_cost("groq:some-model", 1000, 1000) == 0.0
    assert estimate_cost("openai:gpt-4o-mini", 1_000_000, 1_000_000) == pytest.approx(0.75)
    custom = {"groq:x": (1.0, 2.0)}
    assert estimate_cost("groq:x", 500_000, 500_000, custom) == pytest.approx(1.5)


def test_redact_secrets():
    assert "sk-or-abc123" not in redact("key is sk-or-abc123456789 ok")
    assert "secretvalue" not in redact('{"api_key": "secretvalue123"}')
    assert "gsk_abcdef" not in redact("token gsk_abcdef123456")
    assert redact("Authorization: Bearer abcdef123456") == "Authorization: Bearer ***"
    assert redact("normal text stays") == "normal text stays"
