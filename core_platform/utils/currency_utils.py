"""
Currency Utilities

Pure functions for currency formatting.
Used across all services for consistent money display.
"""

from typing import Optional
from decimal import Decimal
from core_platform.utils.logging import get_logger
from core_platform.constants.currency import format_amount_with_unit, get_currency_symbol

logger = get_logger(__name__)


def format_currency(
    amount: Optional[Decimal],
    currency_code: str = "INR",
    include_symbol: bool = True,
    decimals: int = 2
) -> str:
    """
    Format currency amount with proper symbol and unit based on currency configuration.

    This function now uses the centralized currency configuration to provide
    currency-aware formatting (INR → Lakhs/Crores, USD → absolute, etc.)

    Args:
        amount: Amount to format (in base currency units)
        currency_code: ISO currency code (INR, USD, EUR, GBP)
        include_symbol: Whether to include currency symbol
        decimals: Number of decimal places

    Returns:
        Formatted currency string (e.g., "₹50L", "$50,000", "€5M")

    Examples:
        >>> format_currency(Decimal("5000000"), "INR")
        '₹50L'
        >>> format_currency(Decimal("10000000"), "INR")
        '₹1Cr'
        >>> format_currency(Decimal("50000"), "USD")
        '$50,000'
    """
    if amount is None:
        symbol = get_currency_symbol(currency_code) if include_symbol else ""
        return f"{symbol}0"

    try:
        # Convert to float for formatting
        amount_float = float(amount)

        # Use centralized formatting function
        return format_amount_with_unit(
            amount_float,
            currency_code,
            include_symbol,
            decimals
        )

    except Exception as e:
        logger.error(f"Error formatting currency: {e}")
        symbol = get_currency_symbol(currency_code) if include_symbol else ""
        return f"{symbol}{amount}"


# Legacy function for backward compatibility
def format_currency_legacy(
    amount: Optional[Decimal],
    currency: str = "LACS",
    locale: str = "en_IN"
) -> str:
    """
    DEPRECATED: Legacy format_currency function for backward compatibility.

    This function uses the old parameter names (currency="LACS" instead of currency_code="INR").
    Use format_currency() with currency_code parameter instead.

    Args:
        amount: Amount to format
        currency: Unit type (LACS, CRORES) - legacy parameter
        locale: Locale for formatting (unused)

    Returns:
        Formatted currency string
    """
    if amount is None:
        return "₹0"

    try:
        amount_float = float(amount)

        # Map legacy currency parameter to proper formatting
        if currency.upper() in ["LACS", "LAKHS", "LAC"]:
            formatted = f"₹{amount_float:,.2f}L"
        elif currency.upper() in ["CRORES", "CRORE", "CR"]:
            formatted = f"₹{amount_float:,.2f}Cr"
        else:
            formatted = f"₹{amount_float:,.2f}"

        return formatted

    except Exception as e:
        logger.error(f"Error formatting currency: {e}")
        return f"₹{amount}"

