"""Sales-data bot — BotEmber example 2.

Reads sales data from a CSV file using only the standard library.
Have an Excel file? In Excel use File → Save As → CSV, then point
this bot at the CSV. No pandas needed.

Run without any API key (offline demo, fake provider):
    python examples/excel_sales_bot.py --demo

Run live with a free OpenRouter key:
    PowerShell:  $env:OPENROUTER_API_KEY = "your-key"
    bash:        export OPENROUTER_API_KEY="your-key"
    python examples/excel_sales_bot.py [path/to/sales.csv]

CSV columns expected: date, product, quantity, amount
"""

import csv
import io
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from botember import (  # noqa: E402
    Bot,
    ScriptedTransport,
    last_tool_result,
    text_response,
    tool,
    tool_call_response,
)

SAMPLE_CSV = """date,product,quantity,amount
2026-11-02,Notebook,10,4990
2026-11-05,Pen Pack,25,1875
2026-11-12,Notebook,5,2495
2026-12-01,Backpack,3,3597
2026-12-03,Notebook,8,3992
2026-12-09,Pen Pack,40,3000
"""


def load_rows(path: str | None) -> list[dict]:
    if path:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    return list(csv.DictReader(io.StringIO(SAMPLE_CSV)))


ROWS: list[dict] = load_rows(None)


@tool
def total_sales(month: str) -> str:
    """Total sales amount for a month.

    Args:
        month: Month in YYYY-MM format, e.g. "2026-12".
    """
    total = sum(float(r["amount"]) for r in ROWS if r["date"].startswith(month))
    count = sum(1 for r in ROWS if r["date"].startswith(month))
    if count == 0:
        return f"No sales rows found for {month}."
    return f"Total sales in {month}: ₹{total:,.2f} across {count} orders."


@tool
def top_product() -> str:
    """Find the best-selling product by total amount."""
    totals: dict[str, float] = defaultdict(float)
    for row in ROWS:
        totals[row["product"]] += float(row["amount"])
    product, amount = max(totals.items(), key=lambda item: item[1])
    return f"Top product: {product} with ₹{amount:,.2f} in total sales."


def make_bot(demo: bool) -> Bot:
    if demo:
        transport = ScriptedTransport(
            [
                tool_call_response("total_sales", {"month": "2026-12"}),
                lambda messages: text_response(
                    f"December ka hisaab: {last_tool_result(messages)}"
                ),
            ]
        )
        return Bot(model="openrouter/free", tools=[total_sales, top_product],
                   memory=None, transport=transport)
    return Bot(
        model="openrouter/free",
        fallbacks=["groq", "gemini"],
        tools=[total_sales, top_product],
        memory="sqlite",
        max_cost_per_day=0.50,
    )


def main() -> int:
    global ROWS
    demo = "--demo" in sys.argv
    paths = [arg for arg in sys.argv[1:] if not arg.startswith("--")]
    if paths:
        ROWS = load_rows(paths[0])
    if not demo and not os.environ.get("OPENROUTER_API_KEY"):
        print("No OPENROUTER_API_KEY set. Try the offline demo first:")
        print("    python examples/excel_sales_bot.py --demo")
        print("Or get a free key at https://openrouter.ai/keys and set it.")
        return 2
    bot = make_bot(demo)
    if demo:
        question = "December 2026 mein total sales kitni hui?"
        reply = bot.chat(question)
        print(f"You: {question}\nBot: {reply}")
        print(f"(demo mode, answered by {bot.last_trace['model']}, "
              f"tools used: {[t['name'] for t in bot.last_trace['tools']]})")
    else:
        bot.cli()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
