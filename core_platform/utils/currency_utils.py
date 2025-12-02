from decimal import Decimal
from typing import Optional, Union

from core_platform.constants import get_currency_symbol
from core_platform.constants.currency import format_amount_with_unit

DISPLAY_UNIT_LAKHS = {"L", "LAC", "LACS", "LAKHS", "LAKH"}
DISPLAY_UNIT_CRORES = {"CR", "CRORE", "CRORES"}


def normalize_unit(unit: Optional[str]) -> str:
    """
    Normalize currency/display unit strings.

    Default to 'LACS' (system-wide display unit) when not provided.
    """
    if not unit:
        return "LACS"
    return unit.strip().upper()


def to_absolute(amount_display: Decimal, unit: Optional[str]) -> Decimal:
    """
    Convert a display-unit amount (e.g., ₹5 L) to absolute rupees.
    """
    normalized = normalize_unit(unit)
    if normalized in DISPLAY_UNIT_LAKHS:
        return amount_display * Decimal("100000")
    if normalized in DISPLAY_UNIT_CRORES:
        return amount_display * Decimal("10000000")
    # Already absolute (INR, USD, etc.)
    return amount_display


def to_display(amount_abs: Decimal, unit: Optional[str]) -> Decimal:
    """
    Convert absolute rupees back to the configured display unit.
    """
    normalized = normalize_unit(unit)
    if normalized in DISPLAY_UNIT_LAKHS:
        return amount_abs / Decimal("100000")
    if normalized in DISPLAY_UNIT_CRORES:
        return amount_abs / Decimal("10000000")
    return amount_abs


def amount_payload(amount_abs: Decimal, unit: Optional[str]) -> dict:
    """
    Helper to build `{amount_abs, amount_display, currency_unit}` dict snippets.
    """
    normalized = normalize_unit(unit)
    return {
        "amount_abs": float(amount_abs),
        "amount_display": float(to_display(amount_abs, normalized)),
        "currency_unit": normalized,
    }


def format_currency(
    amount: Optional[Union[Decimal, float, int]],
    currency: str = "INR",
    *,
    value_is_display_unit: bool = True,
    decimals: int = 1,
) -> str:
    """
    Format currency for display with optional Lakhs/Crores abbreviations.

    When value_is_display_unit=True for INR, formats with L/Cr suffix based on magnitude
    to maintain consistency across all values.
    """
    if amount is None:
        symbol = get_currency_symbol(currency)
        return f"{symbol}0"

    if isinstance(amount, Decimal):
        amount = float(amount)
    elif not isinstance(amount, (int, float)):
        symbol = get_currency_symbol(currency)
        return f"{symbol}0"

    symbol = get_currency_symbol(currency)

    # For INR with display units (Lakhs), use intelligent unit formatting
    if value_is_display_unit and currency.upper() == "INR":
        # amount is in Lakhs
        # If >= 100 Lakhs (1 Crore), show in Crores
        if abs(amount) >= 100:
            crores_value = amount / 100
            formatted_value = f"{crores_value:,.{decimals}f}"
            return f"{symbol}{formatted_value}Cr"
        else:
            # Show in Lakhs (including very small values like 0.00001L)
            formatted_value = f"{amount:,.{decimals}f}"
            return f"{symbol}{formatted_value}L"

    # For absolute values or non-INR, use threshold-based formatting
    return format_amount_with_unit(
        amount,
        currency_code=currency,
        include_symbol=True,
        decimals=decimals,
    )


def format_currency_full(
    amount: Optional[Union[Decimal, float, int]],
    currency: str = "INR",
    *,
    value_is_display_unit: bool = True,
) -> str:
    """
    Full currency formatting (larger decimal precision).
    """
    return format_currency(amount, currency, value_is_display_unit=value_is_display_unit, decimals=2)

