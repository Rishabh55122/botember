"""Hinglish shop FAQ bot — BotEmber example 3.

A small Indian shop bot that answers in Hinglish, the way customers
actually type on WhatsApp.

Run without any API key (offline demo, fake provider):
    python examples/hinglish_shop_bot.py --demo

Run live with a free OpenRouter key:
    PowerShell:  $env:OPENROUTER_API_KEY = "your-key"
    bash:        export OPENROUTER_API_KEY="your-key"
    python examples/hinglish_shop_bot.py
"""

import os
import sys
from typing import Literal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from botember import (  # noqa: E402
    Bot,
    ScriptedTransport,
    last_tool_result,
    text_response,
    tool,
    tool_call_response,
)

SHOP = {
    "timing": "Dukaan subah 9 baje se raat 9 baje tak khuli hai, Sunday ko 10 se 2.",
    "delivery": "5 km ke andar free home delivery, minimum order ₹299. 30-45 minute lagte hain.",
    "payment": "UPI, cash aur card — teeno chalega. UPI par 2% extra discount!",
    "location": "Main Market, Shop No. 12, bus stand ke paas.",
}

PRICES = {
    "atta 10kg": 425,
    "chawal 5kg": 340,
    "sarso tel 1l": 185,
    "doodh 1l": 66,
    "chini 1kg": 45,
}


@tool
def shop_info(topic: Literal["timing", "delivery", "payment", "location"]) -> str:
    """Get shop information about timing, delivery, payment or location."""
    return SHOP[topic]


@tool
def get_price(item: str) -> str:
    """Get the price of an item in the shop.

    Args:
        item: Item name, e.g. "atta 10kg".
    """
    price = PRICES.get(item.strip().lower())
    if price is None:
        available = ", ".join(sorted(PRICES))
        return f"'{item}' ki price list mein nahi hai. Available: {available}."
    return f"{item} ka daam ₹{price} hai."


SYSTEM_PROMPT = (
    "Tum ek friendly Indian kirana shop ke assistant ho. Customer se "
    "Hinglish mein baat karo (Hindi Roman script mein, thodi English mix). "
    "Price ya shop info ke liye hamesha tools use karo, guess mat karo."
)


def make_bot(demo: bool) -> Bot:
    if demo:
        transport = ScriptedTransport(
            [
                tool_call_response("get_price", {"item": "atta 10kg"}),
                lambda messages: text_response(
                    f"Bhaiya, {last_tool_result(messages)} "
                    "Aur kuch chahiye to batao, delivery bhi ho jayegi! 😊"
                ),
            ]
        )
        return Bot(model="openrouter/free", tools=[shop_info, get_price],
                   memory=None, system_prompt=SYSTEM_PROMPT, transport=transport)
    return Bot(
        model="openrouter/free",
        fallbacks=["groq", "gemini"],
        tools=[shop_info, get_price],
        memory="sqlite",
        system_prompt=SYSTEM_PROMPT,
        max_cost_per_day=0.50,
    )


def main() -> int:
    demo = "--demo" in sys.argv
    if not demo and not os.environ.get("OPENROUTER_API_KEY"):
        print("No OPENROUTER_API_KEY set. Try the offline demo first:")
        print("    python examples/hinglish_shop_bot.py --demo")
        print("Or get a free key at https://openrouter.ai/keys and set it.")
        return 2
    bot = make_bot(demo)
    if demo:
        question = "Bhaiya atta 10kg kitne ka hai?"
        reply = bot.chat(question)
        print(f"You: {question}\nBot: {reply}")
        print(f"(demo mode, answered by {bot.last_trace['model']}, "
              f"tools used: {[t['name'] for t in bot.last_trace['tools']]})")
    else:
        bot.cli()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
