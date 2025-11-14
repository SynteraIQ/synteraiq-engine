"""
Currency configuration constants.

Simple, lightweight currency helpers for getting symbols, locales, and names.
For complex currency operations (conversions, formatting with Babel),
see core_platform/services/finance/shared/budget/currency_service.py

YAGNI: We're keeping this simple. Add complexity only when needed.
"""

from typing import Dict, Any, Optional

# Default currency for the application
DEFAULT_CURRENCY = "INR"

# Currency configuration with symbol, locale, and display name
CURRENCY_CONFIG: Dict[str, Dict[str, Any]] = {
    "INR": {
        "symbol": "₹",
        "locale": "en-IN",
        "name": "Indian Rupee",
        "code": "INR",
    },
    "USD": {
        "symbol": "$",
        "locale": "en-US",
        "name": "US Dollar",
        "code": "USD",
    },
    "EUR": {
        "symbol": "€",
        "locale": "en-EU",
        "name": "Euro",
        "code": "EUR",
    },
    "GBP": {
        "symbol": "£",
        "locale": "en-GB",
        "name": "British Pound",
        "code": "GBP",
    },
}


def get_currency_symbol(currency_code: Optional[str] = None) -> str:
    """
    Get currency symbol for given currency code.

    Args:
        currency_code: ISO currency code (e.g., "INR", "USD").
                      Defaults to DEFAULT_CURRENCY if None.

    Returns:
        Currency symbol (e.g., "₹", "$")

    Examples:
        >>> get_currency_symbol("INR")
        '₹'
        >>> get_currency_symbol("USD")
        '$'
        >>> get_currency_symbol()
        '₹'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    return CURRENCY_CONFIG.get(currency_code, {}).get("symbol", "₹")


def get_currency_locale(currency_code: Optional[str] = None) -> str:
    """
    Get locale string for given currency code.

    Args:
        currency_code: ISO currency code (e.g., "INR", "USD").
                      Defaults to DEFAULT_CURRENCY if None.

    Returns:
        Locale string (e.g., "en-IN", "en-US")

    Examples:
        >>> get_currency_locale("INR")
        'en-IN'
        >>> get_currency_locale("USD")
        'en-US'
        >>> get_currency_locale()
        'en-IN'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    return CURRENCY_CONFIG.get(currency_code, {}).get("locale", "en-IN")


def get_currency_name(currency_code: Optional[str] = None) -> str:
    """
    Get display name for given currency code.

    Args:
        currency_code: ISO currency code (e.g., "INR", "USD").
                      Defaults to DEFAULT_CURRENCY if None.

    Returns:
        Currency display name (e.g., "Indian Rupee", "US Dollar")

    Examples:
        >>> get_currency_name("INR")
        'Indian Rupee'
        >>> get_currency_name("USD")
        'US Dollar'
        >>> get_currency_name()
        'Indian Rupee'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    return CURRENCY_CONFIG.get(currency_code, {}).get("name", "Indian Rupee")


def is_supported_currency(currency_code: str) -> bool:
    """
    Check if a currency code is supported.

    Args:
        currency_code: ISO currency code to check

    Returns:
        True if currency is supported, False otherwise

    Examples:
        >>> is_supported_currency("INR")
        True
        >>> is_supported_currency("XYZ")
        False
    """
    return currency_code in CURRENCY_CONFIG
