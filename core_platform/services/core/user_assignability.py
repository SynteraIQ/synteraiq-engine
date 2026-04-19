"""
Shared checks for whether a user may be linked to org structures (dept, workspace, RoleMap).
"""

from __future__ import annotations

from typing import Any, Optional

from core_platform.constants import USER_STATUS_ACTIVE


def require_active_user_for_assignment(user: Optional[Any]) -> None:
    """Raise ValueError if user is missing or not account-active (users.status)."""
    if not user:
        raise ValueError("User not found")
    if getattr(user, "status", None) != USER_STATUS_ACTIVE:
        raise ValueError("Inactive users cannot be added to departments, workspaces, or business-role mappings")
