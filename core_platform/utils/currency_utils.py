import re
from decimal import Decimal, ROUND_HALF_UP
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
    decimals: int = 2,
) -> str:
    """
    Format currency for display, always in Lacs for INR.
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

    if value_is_display_unit and currency.upper() == "INR":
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


RUPEES_PER_CRORE = Decimal("10000000")
RUPEES_PER_LAKH = Decimal("100000")

_NON_INR_CODES = frozenset({"USD", "EUR", "GBP"})


def _trim_trailing_zeros(s: str) -> str:
    return re.sub(r"\.?0+$", "", s)


def _format_lakhs_digits(lakhs: Decimal) -> str:
    """Format positive lakh remainder (may be fractional) for Cr+L suffix."""
    if lakhs <= 0:
        return ""
    q = lakhs.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q == q.to_integral_value():
        return str(int(q))
    s = f"{q:.2f}"
    return _trim_trailing_zeros(s)


def _indian_group_int(n: int) -> str:
    """Group integer rupees with Indian numbering (e.g. 99000 -> 99,000)."""
    n = abs(int(n))
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def _format_inr_cr_l_rupees(rupees: Decimal) -> str:
    """Format absolute INR rupees as compact ₹10Cr58L (no rounding to whole crores)."""
    symbol = get_currency_symbol("INR")
    if rupees == 0:
        return f"{symbol}0"
    sign = "-" if rupees < 0 else ""
    abs_r = abs(rupees)
    if abs_r < RUPEES_PER_LAKH:
        # Sub-lakh: grouped rupees, integer
        return f"{sign}{symbol}{_indian_group_int(int(abs_r))}"
    crores = int(abs_r // RUPEES_PER_CRORE)
    remainder = abs_r - Decimal(crores) * RUPEES_PER_CRORE
    lakhs = remainder / RUPEES_PER_LAKH
    if crores == 0:
        l_str = _format_lakhs_digits(lakhs)
        return f"{sign}{symbol}{l_str}L"
    out = f"{sign}{symbol}{crores}Cr"
    l_str = _format_lakhs_digits(lakhs)
    if l_str:
        out += f"{l_str}L"
    return out


def format_inr_cr_l(
    amount: Optional[Union[Decimal, float, int]],
    *,
    currency_unit: Optional[str] = None,
) -> str:
    """
    Format budget amounts as Indian-style ₹10Cr58L from stored values.

    `amount` is interpreted with `currency_unit` via `to_absolute` (LACS = lakhs, etc.).
    Non-INR ISO codes fall back to `format_amount_with_unit`.
    """
    if amount is None:
        return f"{get_currency_symbol('INR')}0"
    try:
        d = Decimal(str(amount))
    except Exception:
        return f"{get_currency_symbol('INR')}0"

    cu = normalize_unit(currency_unit)
    if cu in _NON_INR_CODES:
        return format_amount_with_unit(float(d), currency_code=cu, include_symbol=True, decimals=2)

    rupees = to_absolute(d, currency_unit)
    return _format_inr_cr_l_rupees(rupees)

