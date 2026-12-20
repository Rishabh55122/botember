"""BotEmber — spark your first AI bot.

Turn any Python function into an AI tool, and any bot into a CLI/web
app, in a few lines. Free-model-first, zero dependencies.

>>> from botember import Bot, tool
>>>
>>> @tool
... def get_order_status(order_id: str) -> str:
...     \"\"\"Check delivery status of an order.\"\"\"
...     return "Out for delivery"
>>>
>>> bot = Bot(model="openrouter/free", tools=[get_order_status])
>>> bot.chat("Where is order 123?")  # needs OPENROUTER_API_KEY set
"""

from .bot import Bot
from .errors import (
    BotEmberError,
    ConfigurationError,
    CostCapExceeded,
    ProviderError,
    ToolValidationError,
)
from .mock import ScriptedTransport, last_tool_result, text_response, tool_call_response
from .tool import Tool, tool

__version__ = "0.1.0"

__all__ = [
    "Bot",
    "tool",
    "Tool",
    "BotEmberError",
    "ConfigurationError",
    "CostCapExceeded",
    "ProviderError",
    "ToolValidationError",
    "ScriptedTransport",
    "text_response",
    "tool_call_response",
    "last_tool_result",
    "__version__",
]
