"""Exceptions raised by BotEmber."""

from __future__ import annotations


class BotEmberError(Exception):
    """Base class for all BotEmber errors."""


class ProviderError(BotEmberError):
    """A model provider request failed.

    Attributes:
        status: HTTP status code, or ``None`` for network/timeout failures.
        retryable: Whether the router may fall back to the next model.
            True for 429, 5xx, timeouts, connection errors and missing
            API keys; False for other 4xx responses.
        provider: Name of the provider that failed, if known.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retryable: bool = False,
        provider: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retryable = retryable
        self.provider = provider


class CostCapExceeded(BotEmberError):
    """The daily cost cap (``max_cost_per_day``) has been reached."""


class ToolValidationError(BotEmberError):
    """Tool arguments failed validation. The message is model-friendly:
    it is fed back to the model so it can correct itself."""


class ConfigurationError(BotEmberError):
    """BotEmber was configured incorrectly (bad model string, etc.)."""
