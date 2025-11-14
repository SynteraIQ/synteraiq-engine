"""
Constants package for core platform.

This package contains shared constants used across the application,
including currency configurations, locale settings, and other
application-wide constant values.
"""

from core_platform.constants.currency import (
    CURRENCY_CONFIG,
    DEFAULT_CURRENCY,
    get_currency_symbol,
    get_currency_locale,
    get_currency_name,
    is_supported_currency,
)

__all__ = [
    "CURRENCY_CONFIG",
    "DEFAULT_CURRENCY",
    "get_currency_symbol",
    "get_currency_locale",
    "get_currency_name",
    "is_supported_currency",
]
