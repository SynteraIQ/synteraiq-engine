"""
Number formatting utilities shared across API and core services.

Used to format numeric values using the configured number-format metadata
without creating circular imports between core services and API mappers.
"""

from typing import Optional

from core_platform.constants.currency import get_number_format_config


def format_number(value: Optional[float], notation: str = "indian", currency: str = "INR") -> str:
    """
    Format number with proper comma notation and units.

    Args:
        value: Number to format
        notation: "indian", "international", or "absolute"
        currency: Currency code (currently only INR supported, kept for API compatibility)

    Returns:
        Formatted number with appropriate units (e.g., "₹50.00 L", "₹5.00 Cr")
    """
    if value is None:
        return "0"

    try:
        num = float(value)

        format_config = get_number_format_config(notation)
        units = format_config["units"]

        for unit in units:
            if abs(num) >= unit["threshold"]:
                value_in_unit = num / unit["divisor"]
                suffix = unit["suffix"]

                if suffix:
                    # Use 2 decimal places for financial display
                    formatted = f"{value_in_unit:,.2f}"
                    return f"₹{formatted} {suffix}"
                return f"₹{int(num):,}"

        return f"₹{int(num):,}"
    except (ValueError, TypeError):
        return str(value)


# Backward-compatible alias expected by some mappers
def to_display_unit(value: Optional[float], currency: str = "INR", notation: str = "indian") -> str:
    """
    Alias for format_number to preserve legacy imports.
    """
    return format_number(value=value, notation=notation, currency=currency)
