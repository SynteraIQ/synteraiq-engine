"""
Fiscal Year Utilities

Centralized fiscal year determination for the CapEx system.
Indian fiscal year runs from April 1 to March 31.

Example:
- If current date is January 15, 2025 → Fiscal Year is 2025 (FY 2025-26)
- If current date is May 15, 2025 → Fiscal Year is 2026 (FY 2025-26)

This ensures consistency across all budget queries, proposal creation, and displays.
"""

from datetime import datetime
from typing import Optional
from functools import lru_cache
import logging

logger = logging.getLogger(__name__)


def get_current_fiscal_year(date: Optional[datetime] = None) -> int:
    """
    Get the current fiscal year based on Indian fiscal year (April to March).

    Indian fiscal year runs from April 1 to March 31.
    - If date is between April 1 and March 31, fiscal year = calendar year + 1
    - If date is before April 1, fiscal year = calendar year

    Args:
        date: Optional datetime to calculate fiscal year for. Defaults to now().

    Returns:
        int: Current fiscal year (e.g., 2026 for FY 2025-26)

    Examples:
        >>> get_current_fiscal_year(datetime(2025, 1, 15))  # January 2025
        2025
        >>> get_current_fiscal_year(datetime(2025, 5, 15))  # May 2025
        2026
        >>> get_current_fiscal_year(datetime(2025, 4, 1))   # April 1, 2025
        2026
    """
    if date is None:
        date = datetime.now()

    year = date.year
    month = date.month

    # Indian fiscal year: April (4) to March (3)
    # If month >= April, fiscal year is next calendar year
    if month >= 4:
        fiscal_year = year + 1
    else:
        fiscal_year = year

    return fiscal_year


@lru_cache(maxsize=128)
def get_fiscal_year_for_date(year: int, month: int, day: int) -> int:
    """
    Cached version of get_current_fiscal_year for specific dates.

    This is useful when you need to calculate fiscal year for many dates
    and want to cache the results.

    Args:
        year: Year (e.g., 2025)
        month: Month (1-12)
        day: Day (1-31)

    Returns:
        int: Fiscal year for that date
    """
    return get_current_fiscal_year(datetime(year, month, day))


def get_fiscal_year_range(fiscal_year: int) -> tuple[datetime, datetime]:
    """
    Get the start and end dates for a fiscal year.

    Args:
        fiscal_year: Fiscal year (e.g., 2026 for FY 2025-26)

    Returns:
        tuple: (start_date, end_date) where:
            - start_date: April 1 of previous calendar year
            - end_date: March 31 of fiscal year calendar year

    Examples:
        >>> start, end = get_fiscal_year_range(2026)
        >>> start  # datetime(2025, 4, 1)
        >>> end    # datetime(2026, 3, 31)
    """
    # Fiscal year 2026 = April 1, 2025 to March 31, 2026
    start_date = datetime(fiscal_year - 1, 4, 1)
    end_date = datetime(fiscal_year, 3, 31)
    return (start_date, end_date)


def is_current_fiscal_year(fiscal_year: int, date: Optional[datetime] = None) -> bool:
    """
    Check if a given fiscal year is the current fiscal year.

    Args:
        fiscal_year: Fiscal year to check
        date: Optional date to check against. Defaults to now().

    Returns:
        bool: True if fiscal_year matches current fiscal year
    """
    return fiscal_year == get_current_fiscal_year(date)


def get_fiscal_year_display(fiscal_year: int) -> str:
    """
    Get display string for fiscal year.

    Args:
        fiscal_year: Fiscal year (e.g., 2026)

    Returns:
        str: Display string (e.g., "FY 2025-26")

    Examples:
        >>> get_fiscal_year_display(2026)
        "FY 2025-26"
        >>> get_fiscal_year_display(2025)
        "FY 2024-25"
    """
    prev_year = fiscal_year - 1
    short_prev = str(prev_year)[-2:]
    short_current = str(fiscal_year)[-2:]
    return f"FY {short_prev}-{short_current}"


# For backward compatibility and convenience
CURRENT_FISCAL_YEAR = get_current_fiscal_year()

