"""
Account Membership Service - Business logic for user-account assignments

Clean architecture implementation:
- Uses AccountMembershipRepository for data access
- Handles business logic for account memberships
- Provides high-level operations for user-account management
- Follows same pattern as DepartmentMembershipService and WorkspaceMembershipService
- KISS model: Simple, focused, easy to understand
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.core.account_membership import AccountMembershipRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.repositories.core.account import AccountRepository
from core_platform.entities.core.memberships import AccountMembership


class AccountMembershipService:
    """
    Service for managing account memberships.

    Handles business logic for:
    - Assigning users to accounts
    - Removing users from accounts
    - Listing account members
    - Listing user accounts
    - Managing membership roles and status

    Note: In our model, users typically belong to ONE account (tenant).
    Multi-account scenarios are supported but less common.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self._account_membership_repo = AccountMembershipRepository(session)
        self._user_repo = UserRepository(session)
        self._account_repo = AccountRepository(session)

    # ---------- User-Account Assignment ----------

    async def assign_user_to_account(
        self,
        user_id: UUID,
        account_id: UUID,
        *,
        role_hint: str = 'member',
        status: str = 'active',
        created_by: Optional[UUID] = None,
        **kwargs
    ) -> AccountMembership:
        """
        Assign a user to an account.

        Args:
            user_id: User to assign
            account_id: Account to assign to
            role_hint: Role hint (owner, admin, member, viewer) - display only
            status: Membership status (active, invited, suspended)
            created_by: User ID who created this assignment
            **kwargs: Additional attributes for the membership

        Returns:
            AccountMembership entity

        Raises:
            ValueError: If user or account doesn't exist
        """
        # Validate user exists
        user = await self._user_repo.get_by_id(user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")

        # Validate account exists
        account = await self._account_repo.get_by_id(account_id)
        if not account:
            raise ValueError(f"Account {account_id} not found")

        # Validate role_hint
        valid_roles = ['owner', 'admin', 'member', 'viewer']
        if role_hint not in valid_roles:
            raise ValueError(f"Invalid role_hint '{role_hint}'. Must be one of: {valid_roles}")

        # Validate status
        valid_statuses = ['active', 'invited', 'suspended']
        if status not in valid_statuses:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {valid_statuses}")

        # Create membership (or update if exists)
        membership = await self._account_membership_repo.add_user_to_account(
            account_id=account_id,
            user_id=user_id,
            role_hint=role_hint,
            status=status,
            created_by=created_by,
            **kwargs
        )

        return membership

    async def remove_user_from_account(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> bool:
        """
        Remove a user from an account.

        Args:
            user_id: User to remove
            account_id: Account to remove from

        Returns:
            True if removed, False if not found
        """
        # Check if membership exists
        membership = await self._account_membership_repo.get(account_id, user_id)
        if not membership:
            return False

        # Remove membership
        await self._account_membership_repo.remove(account_id, user_id)
        return True

    async def update_membership_role(
        self,
        user_id: UUID,
        account_id: UUID,
        *,
        role_hint: str,
        status: Optional[str] = None,
        updated_by: Optional[UUID] = None
    ) -> Optional[AccountMembership]:
        """
        Update a user's role within an account.

        Args:
            user_id: User to update
            account_id: Account to update in
            role_hint: New role hint
            status: New status (optional)
            updated_by: User ID who made the update

        Returns:
            Updated AccountMembership or None if not found
        """
        # Validate role_hint
        valid_roles = ['owner', 'admin', 'member', 'viewer']
        if role_hint not in valid_roles:
            raise ValueError(f"Invalid role_hint '{role_hint}'. Must be one of: {valid_roles}")

        # Check if membership exists
        membership = await self._account_membership_repo.get(account_id, user_id)
        if not membership:
            return None

        # Update membership
        updated_membership = await self._account_membership_repo.update_member_role(
            account_id=account_id,
            user_id=user_id,
            role_hint=role_hint,
            status=status,
            updated_by=updated_by
        )

        return updated_membership

    # ---------- Query Operations ----------

    async def get_account_members(
        self,
        account_id: UUID,
        *,
        active_only: bool = True
    ) -> List[AccountMembership]:
        """
        Get all members of an account.

        Args:
            account_id: Account to get members for
            active_only: Only return active memberships

        Returns:
            List of AccountMembership entities
        """
        memberships = await self._account_membership_repo.list_users(account_id)

        if active_only:
            memberships = [m for m in memberships if m.status == 'active']

        return memberships

    async def get_user_accounts(
        self,
        user_id: UUID,
        *,
        active_only: bool = True
    ) -> List[AccountMembership]:
        """
        Get all accounts a user belongs to.

        Args:
            user_id: User to get accounts for
            active_only: Only return active memberships

        Returns:
            List of AccountMembership entities
        """
        memberships = await self._account_membership_repo.list_accounts_for_user(user_id)

        if active_only:
            memberships = [m for m in memberships if m.status == 'active']

        return memberships

    async def get_account_member_count(
        self,
        account_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of members in an account.

        Args:
            account_id: Account to count members for
            active_only: Only count active memberships

        Returns:
            Number of members
        """
        return await self._account_membership_repo.count_members(
            account_id=account_id,
            active_only=active_only
        )

    async def get_user_account_count(
        self,
        user_id: UUID,
        *,
        active_only: bool = True
    ) -> int:
        """
        Get the number of accounts a user belongs to.

        Args:
            user_id: User to count accounts for
            active_only: Only count active memberships

        Returns:
            Number of accounts
        """
        memberships = await self.get_user_accounts(user_id, active_only=active_only)
        return len(memberships)

    # ---------- Validation Operations ----------

    async def is_user_in_account(
        self,
        user_id: UUID,
        account_id: UUID,
        *,
        active_only: bool = True
    ) -> bool:
        """
        Check if a user is a member of an account.

        Args:
            user_id: User to check
            account_id: Account to check
            active_only: Only check active memberships

        Returns:
            True if user is a member, False otherwise
        """
        membership = await self._account_membership_repo.get(account_id, user_id)

        if not membership:
            return False

        if active_only and membership.status != 'active':
            return False

        return True

    async def get_user_role(
        self,
        user_id: UUID,
        account_id: UUID
    ) -> Optional[str]:
        """
        Get a user's role within an account.

        Args:
            user_id: User to get role for
            account_id: Account to get role in

        Returns:
            Role string or None if not a member
        """
        membership = await self._account_membership_repo.get(account_id, user_id)

        if not membership:
            return None

        return membership.role_hint

