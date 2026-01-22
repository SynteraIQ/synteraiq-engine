"""
Display Utilities

Pure functions for formatting data for display.
Used across all services for consistent user-facing data.
"""

from typing import Optional, Dict, Any
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


def get_user_display_name(user: Optional[Dict[str, Any]]) -> Optional[str]:
    """
    Get user display name from user dict.

    Pure function - no database access.

    Args:
        user: User dict with keys: first_name, last_name, email, display_name, full_name

    Returns:
        Display name string or None
    """
    if not user:
        return None

    try:
        # Try display_name first (pre-computed)
        if user.get('display_name'):
            return user['display_name']

        # Try full_name
        if user.get('full_name'):
            return user['full_name']

        # Try first + last name
        first_name = user.get('first_name')
        last_name = user.get('last_name')
        if first_name and last_name:
            return f"{first_name} {last_name}"
        elif first_name:
            return first_name

        # Fallback to email
        return user.get('email', None)

    except Exception as e:
        logger.error(f"Error getting user display name: {e}")
        return None


def count_attachments(entity: Any) -> int:
    """
    Count attachments on an entity.

    Pure function - just counts a relationship.

    Args:
        entity: Entity with potential attachments relationship

    Returns:
        Number of attachments (0 if none)
    """
    if hasattr(entity, 'attachments') and entity.attachments:
        return len(entity.attachments)
    return 0

