"""
Number formatting utilities shared across API and core services.

Used to format numeric values using the configured number-format metadata
without creating circular imports between core services and API mappers.
"""

from decimal import Decimal
from typing import Optional, Union

from core_platform.constants.currency import get_number_format_config


def format_number(value: Optional[Union[Decimal, float, int]], notation: str = "indian", currency: str = "INR") -> str:
    """
    Format number with proper comma notation and units.

    Preserves Decimal precision until final formatting step to avoid floating point errors.

    Args:
        value: Number to format (Decimal, float, or int)
        notation: "indian", "international", or "absolute"
        currency: Currency code (currently only INR supported, kept for API compatibility)

    Returns:
        Formatted number with appropriate units (e.g., "₹50.00 L", "₹5.00 Cr")
    """
    if value is None:
        return "0"

    try:
        # Convert to Decimal for precise arithmetic, only convert to float at the end for formatting
        if isinstance(value, Decimal):
            num_decimal = value
        else:
            num_decimal = Decimal(str(value))  # Convert via string to preserve precision

        format_config = get_number_format_config(notation)
        units = format_config["units"]

        for unit in units:
            threshold = Decimal(str(unit["threshold"]))
            divisor = Decimal(str(unit["divisor"]))

            if abs(num_decimal) >= threshold:
                # Use Decimal division to preserve precision
                value_in_unit_decimal = num_decimal / divisor
                suffix = unit["suffix"]

                if suffix:
                    # Convert to float only at the very end for formatting
                    value_in_unit = float(value_in_unit_decimal)
                    # Use 2 decimal places for financial display
                    formatted = f"{value_in_unit:,.2f}"
                    return f"₹{formatted} {suffix}"
                # Convert to int for absolute display
                num_int = int(num_decimal)
                return f"₹{num_int:,}"

        # Fallback: absolute rupees with commas
        num_int = int(num_decimal)
        return f"₹{num_int:,}"
    except (ValueError, TypeError):
        return str(value)

