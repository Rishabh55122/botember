"""Order-status bot — BotEmber example 1.

Run without any API key (offline demo, fake provider):
    python examples/order_bot.py --demo

Run live with a free OpenRouter key:
    PowerShell:  $env:OPENROUTER_API_KEY = "your-key"
    bash:        export OPENROUTER_API_KEY="your-key"
    python examples/order_bot.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from botember import (  # noqa: E402
    Bot,
    ScriptedTransport,
    last_tool_result,
    text_response,
    tool,
    tool_call_response,
)

# Pretend database — swap with your real lookup.
ORDERS = {
    "123": "Out for delivery, arriving today by 7 PM.",
    "124": "Packed and shipped, arriving in 2 days.",
    "125": "Delivered yesterday. Enjoy!",
}


@tool
def get_order_status(order_id: str) -> str:
    """Check delivery status of an order.

    Args:
        order_id: The order number, e.g. "123".
    """
    return ORDERS.get(order_id, f"No order found with id {order_id}.")


@tool(needs_approval=True)
def refund(order_id: str, amount: float) -> str:
    """Refund a customer. A human approves before this runs."""
    return f"Refund of ₹{amount:.2f} started for order {order_id}."


def make_bot(demo: bool) -> Bot:
    if demo:
        # Scripted fake model: calls the tool, then answers from its result.
        transport = ScriptedTransport(
            [
                tool_call_response("get_order_status", {"order_id": "123"}),
                lambda messages: text_response(
                    f"Your order 123 update: {last_tool_result(messages)}"
                ),
            ]
        )
        return Bot(model="openrouter/free", tools=[get_order_status, refund],
                   memory=None, transport=transport)
    return Bot(
        model="openrouter/free",
        fallbacks=["groq", "gemini"],
        tools=[get_order_status, refund],
        memory="sqlite",
        max_cost_per_day=0.50,
    )


def main() -> int:
    demo = "--demo" in sys.argv
    if not demo and not os.environ.get("OPENROUTER_API_KEY"):
        print("No OPENROUTER_API_KEY set. Try the offline demo first:")
        print("    python examples/order_bot.py --demo")
        print("Or get a free key at https://openrouter.ai/keys and set it:")
        print('    PowerShell:  $env:OPENROUTER_API_KEY = "your-key"')
        print('    bash:        export OPENROUTER_API_KEY="your-key"')
        return 2
    bot = make_bot(demo)
    if demo:
        reply = bot.chat("Where is order 123?")
        print(f"You: Where is order 123?\nBot: {reply}")
        print(f"(demo mode, answered by {bot.last_trace['model']}, "
              f"tools used: {[t['name'] for t in bot.last_trace['tools']]})")
    else:
        bot.cli()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
