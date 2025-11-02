"""
User Fetch Mixin

Provides batch user fetching functionality for services.
"""

from typing import Dict, Any, Set
from uuid import UUID

from core_platform.repositories.core.user import UserRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class UserFetchMixin:
    """
    Mixin for batch fetching users.

    Requires:
        - self.session (AsyncSession)

    Provides:
        - batch_fetch_users() method
    """

    async def batch_fetch_users(self, user_ids: Set[UUID]) -> Dict[UUID, Dict[str, Any]]:
        """
        Batch fetch users by IDs.

        Returns a dict mapping user_id → user data dict with standardized fields:
        - id, email, first_name, last_name, display_name, full_name

        Args:
            user_ids: Set of user IDs to fetch

        Returns:
            Dict mapping user_id → user data dict
        """
        if not user_ids:
            return {}

        user_repo = UserRepository(self.session)
        users = await user_repo.get_many_by_ids(list(user_ids))

        logger.info(f"🔧 Batch user fetch: requested {len(user_ids)} users, got {len(users)} users")

        users_map = {}
        for user in users:
            users_map[user.id] = {
                'id': user.id,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'display_name': f"{user.first_name} {user.last_name}".strip() if user.first_name or user.last_name else user.email,
                'full_name': f"{user.first_name} {user.last_name}".strip() if user.first_name and user.last_name else None
            }

        # Log missing users
        missing_users = user_ids - {u.id for u in users}
        if missing_users:
            logger.warning(f"⚠️ Missing users in DB: {missing_users}")

        return users_map

