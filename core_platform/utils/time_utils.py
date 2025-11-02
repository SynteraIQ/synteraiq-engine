"""
Time Utilities

Pure functions for time calculations and formatting.
Used across all services for consistent time handling.
"""

from typing import Optional
from datetime import datetime, timezone
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def calculate_tat(
    submitted_at: Optional[datetime],
    approved_at: Optional[datetime] = None,
    rejected_at: Optional[datetime] = None,
    status: Optional[str] = None
) -> Optional[str]:
    """
    Calculate Turn Around Time display string.

    Pure function - just calculates time difference.

    Args:
        submitted_at: When the item was submitted
        approved_at: When approved (if applicable)
        rejected_at: When rejected (if applicable)
        status: Current status

    Returns:
        TAT display string (e.g., "2d 5h", "3h", "45m") or None
    """
    if not submitted_at:
        return None

    try:
        # Make sure we have timezone-aware datetime for now
        now = datetime.now(timezone.utc)

        # Ensure submitted_at is timezone-aware
        if submitted_at.tzinfo is None:
            submitted_at = submitted_at.replace(tzinfo=timezone.utc)

        # Determine end time
        if approved_at:
            end_time = approved_at
            if end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)
        elif rejected_at or (status and status.lower() == 'rejected'):
            end_time = rejected_at if rejected_at else now
            if end_time.tzinfo is None:
                end_time = end_time.replace(tzinfo=timezone.utc)
        else:
            # Pending - calculate from submission to now
            end_time = now

        time_diff = end_time - submitted_at

        # Format TAT display
        days = time_diff.days
        hours = time_diff.seconds // 3600

        if days > 0:
            return f"{days}d {hours}h"
        elif hours > 0:
            return f"{hours}h"
        else:
            minutes = time_diff.seconds // 60
            return f"{minutes}m"

    except Exception as e:
        logger.error(f"Error calculating TAT: {e}")
        return None

