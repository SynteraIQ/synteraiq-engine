"""
Currency Utilities

Pure functions for currency formatting.
Used across all services for consistent money display.
"""

from typing import Optional
from decimal import Decimal
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def format_currency(
    amount: Optional[Decimal],
    currency: str = "LACS",
    locale: str = "en_IN"
) -> str:
    """
    Format currency amount with proper symbol and formatting.

    Pure function - just formats the amount.

    Args:
        amount: Amount to format
        currency: Currency code (LACS, CRORES, USD, etc.)
        locale: Locale for formatting (default: en_IN)

    Returns:
        Formatted currency string (e.g., "₹1,234,567.89")
    """
    if amount is None:
        return "₹0"

    try:
        # Convert to float for formatting
        amount_float = float(amount)

        # Format based on currency
        if currency.upper() in ["LACS", "LAKHS", "LAC"]:
            # Display in Lakhs with L suffix
            formatted = f"₹{amount_float:,.2f}L"
        elif currency.upper() in ["CRORES", "CRORE", "CR"]:
            # Display in Crores with Cr suffix
            formatted = f"₹{amount_float:,.2f}Cr"
        else:
            # Default formatting
            formatted = f"₹{amount_float:,.2f}"

        return formatted

    except Exception as e:
        logger.error(f"Error formatting currency: {e}")
        return f"₹{amount}"

