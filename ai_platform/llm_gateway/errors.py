"""Gateway-specific exception hierarchy."""


class LLMError(Exception):
    """Base exception for LLM gateway errors."""


class RateLimitError(LLMError):
    """Raised when a provider signals rate limiting."""


class InvalidRequestError(LLMError):
    """Raised when a request payload is invalid for the provider."""


class ProviderError(LLMError):
    """Raised when a provider interaction fails."""


__all__ = [
    "LLMError",
    "RateLimitError",
    "InvalidRequestError",
    "ProviderError",
]
