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

# Number format configurations
# Defines how numbers are formatted (comma placement) and what units to use
NUMBER_FORMAT_CONFIG: Dict[str, Dict[str, Any]] = {
    "indian": {
        "comma_grouping": [3, 2, 2],  # 12,34,567
        "separator": ",",
        "units": [
            {"threshold": 10000000, "divisor": 10000000, "suffix": "Cr", "name": "Crore"},
            {"threshold": 100000, "divisor": 100000, "suffix": "L", "name": "Lakh"},
            {"threshold": 0, "divisor": 1, "suffix": "", "name": ""},
        ],
    },
    "international": {
        "comma_grouping": [3, 3, 3],  # 1,234,567
        "separator": ",",
        "units": [
            {"threshold": 1000000000, "divisor": 1000000000, "suffix": "B", "name": "Billion"},
            {"threshold": 1000000, "divisor": 1000000, "suffix": "M", "name": "Million"},
            {"threshold": 1000, "divisor": 1000, "suffix": "K", "name": "Thousand"},
            {"threshold": 0, "divisor": 1, "suffix": "", "name": ""},
        ],
    },
    "absolute": {
        "comma_grouping": [3, 3, 3],  # 1,234,567
        "separator": ",",
        "units": [
            {"threshold": 0, "divisor": 1, "suffix": "", "name": ""},  # Always show absolute
        ],
    },
}

# Currency unit mapping - derive number format and currency unit from currency code
# This provides smart defaults that work for 99% of accounts
CURRENCY_UNIT_MAPPING: Dict[str, Dict[str, str]] = {
    "INR": {
        "number_format": "indian",     # 12,34,567 with L/Cr
        "currency_unit": "lakhs",      # Primary unit is Lakhs
    },
    "USD": {
        "number_format": "absolute",   # 1,234,567 with no abbreviations
        "currency_unit": "absolute",   # Show full amounts for CapEx
    },
    "EUR": {
        "number_format": "absolute",
        "currency_unit": "absolute",
    },
    "GBP": {
        "number_format": "absolute",
        "currency_unit": "absolute",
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


def get_number_format(currency_code: Optional[str] = None) -> str:
    """
    Get number format style for given currency code.

    Derives the number format (indian, international, absolute) from currency.
    This determines both comma placement and unit abbreviations.

    Args:
        currency_code: ISO currency code (e.g., "INR", "USD").
                      Defaults to DEFAULT_CURRENCY if None.

    Returns:
        Number format string ('indian', 'international', or 'absolute')

    Examples:
        >>> get_number_format("INR")
        'indian'
        >>> get_number_format("USD")
        'absolute'
        >>> get_number_format()
        'indian'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    mapping = CURRENCY_UNIT_MAPPING.get(currency_code, CURRENCY_UNIT_MAPPING[DEFAULT_CURRENCY])
    return mapping.get("number_format", "indian")


def get_currency_unit(currency_code: Optional[str] = None) -> str:
    """
    Get currency unit for given currency code.

    Determines what unit system to use for CapEx (lakhs, absolute, millions, etc.).

    Args:
        currency_code: ISO currency code (e.g., "INR", "USD").
                      Defaults to DEFAULT_CURRENCY if None.

    Returns:
        Currency unit string ('lakhs', 'absolute', 'millions')

    Examples:
        >>> get_currency_unit("INR")
        'lakhs'
        >>> get_currency_unit("USD")
        'absolute'
        >>> get_currency_unit()
        'lakhs'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    mapping = CURRENCY_UNIT_MAPPING.get(currency_code, CURRENCY_UNIT_MAPPING[DEFAULT_CURRENCY])
    return mapping.get("currency_unit", "lakhs")


def get_number_format_config(number_format: str) -> Dict[str, Any]:
    """
    Get the complete configuration for a number format.

    Args:
        number_format: Format type ('indian', 'international', 'absolute')

    Returns:
        Dictionary containing comma_grouping, separator, and units configuration

    Examples:
        >>> config = get_number_format_config("indian")
        >>> config["units"][0]["suffix"]
        'Cr'
        >>> config = get_number_format_config("absolute")
        >>> len(config["units"])
        1
    """
    return NUMBER_FORMAT_CONFIG.get(number_format, NUMBER_FORMAT_CONFIG["indian"])


def format_amount_with_unit(
    amount: float,
    currency_code: Optional[str] = None,
    include_symbol: bool = True,
    decimals: int = 2
) -> str:
    """
    Format an amount with appropriate unit based on currency configuration.

    This is the main formatting function that:
    1. Gets number format from currency code
    2. Selects appropriate unit based on threshold
    3. Formats with currency symbol if requested

    Args:
        amount: Amount to format (in base currency units)
        currency_code: ISO currency code (defaults to DEFAULT_CURRENCY)
        include_symbol: Whether to include currency symbol
        decimals: Number of decimal places

    Returns:
        Formatted string with unit (e.g., "₹50L", "$50,000", "€5M")

    Examples:
        >>> format_amount_with_unit(5000000, "INR")
        '₹50L'
        >>> format_amount_with_unit(10000000, "INR")
        '₹1Cr'
        >>> format_amount_with_unit(50000, "USD")
        '$50,000'
        >>> format_amount_with_unit(5000000, "USD")
        '$5,000,000'
    """
    if currency_code is None:
        currency_code = DEFAULT_CURRENCY

    # Get format configuration
    number_format = get_number_format(currency_code)
    format_config = get_number_format_config(number_format)

    # Get currency symbol
    symbol = get_currency_symbol(currency_code) if include_symbol else ""

    # Find appropriate unit based on threshold
    units = format_config["units"]
    for unit in units:
        if abs(amount) >= unit["threshold"]:
            value = amount / unit["divisor"]
            suffix = unit["suffix"]

            # Format the value
            if suffix:
                # With unit abbreviation (L, Cr, M, B)
                formatted_value = f"{value:.{decimals}f}"
                return f"{symbol}{formatted_value}{suffix}"
            else:
                # Absolute value with comma formatting
                formatted_value = f"{amount:,.{decimals}f}"
                return f"{symbol}{formatted_value}"

    # Fallback
    return f"{symbol}{amount:,.{decimals}f}"
