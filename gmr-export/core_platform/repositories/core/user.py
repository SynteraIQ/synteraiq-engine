"""
User Repository - Data access layer for user entities
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, exists
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core.user import User
from core_platform.constants import USER_STATUS_ACTIVE, UserStatus
from core_platform.entities.core.rbac import UserRole
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.memberships import (
    DepartmentMembership,
    AccountMembership,
    WorkspaceMembership
)
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.search import build_tokenized_search

class UserRepository(BaseRepository[User]):
    """Repository for user data operations"""

    def __init__(self, session: AsyncSession):
        super().__init__(User, session)

    async def get_by_id(self, user_id: UUID) -> Optional[User]:
        """
        Get user by ID.

        Args:
            user_id: User ID

        Returns:
            User if found, None otherwise
        """
        from core_platform.entities.core.rbac import Role, RolePermission

        stmt = select(User).where(
            and_(
                User.id == user_id
            )
        ).options(
            selectinload(User.user_roles)
                .selectinload(UserRole.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            selectinload(User.department_memberships).selectinload(DepartmentMembership.department),
            selectinload(User.account_memberships).selectinload(AccountMembership.account),
            selectinload(User.workspace_memberships).selectinload(WorkspaceMembership.workspace)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> Optional[User]:
        """
        Get user by email.

        Args:
            email: User email

        Returns:
            User if found, None otherwise
        """
        from core_platform.entities.core.rbac import Role, RolePermission

        stmt = select(User).where(
            and_(
                User.email == email.lower()
            )
        ).options(
            selectinload(User.user_roles)
                .selectinload(UserRole.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            selectinload(User.department_memberships).selectinload(DepartmentMembership.department),
            selectinload(User.account_memberships).selectinload(AccountMembership.account),
            selectinload(User.workspace_memberships).selectinload(WorkspaceMembership.workspace)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def exists_by_email(self, email: str) -> bool:
        """
        Check if a user exists with the given email.

        Args:
            email: User email to check

        Returns:
            True if user exists, False otherwise
        """
        stmt = select(exists().where(User.email == email.lower()))
        result = await self.session.execute(stmt)
        return result.scalar()

    async def get_by_username(self, username: str) -> Optional[User]:
        """
        Get user by username (stored in settings).

        Args:
            username: Username

        Returns:
            User if found, None otherwise
        """
        # Since User doesn't have a username field, we'll return None for now
        # This functionality can be added later if needed
        return None

    async def get_by_sso(self, provider: str, sso_id: str) -> Optional[User]:
        """
        Get user by SSO provider and ID (stored in settings).

        Args:
            provider: SSO provider name
            sso_id: SSO user ID

        Returns:
            User if found, None otherwise
        """
        # Since User doesn't have SSO fields, we'll return None for now
        # This functionality can be added later if needed
        return None

    async def get_users_by_account(
        self,
        account_id: UUID,
        status: Optional[UserStatus] = None,
        role_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[User]:
        """
        Get all users in an account.

        Args:
            account_id: Account ID
            status: Optional user status filter
            role_id: Optional role filter
            limit: Maximum results
            offset: Result offset

        Returns:
            List of users
        """
        stmt = select(User).join(UserRole).where(
            and_(
                UserRole.account_id == account_id
            )
        ).distinct()

        if status:
            stmt = stmt.where(User.status == status)

        if role_id:
            stmt = stmt.where(UserRole.role_id == role_id)

        stmt = stmt.options(
            selectinload(User.user_roles).selectinload(UserRole.role),
            selectinload(User.department_memberships).selectinload(DepartmentMembership.department),
            selectinload(User.workspace_memberships).selectinload(WorkspaceMembership.workspace),
        )
        stmt = stmt.limit(limit).offset(offset)
        stmt = stmt.order_by(User.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_users_by_workspace(
        self,
        workspace_id: UUID,
        status: Optional[UserStatus] = None,
        role_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[User]:
        """
        Get all users in a workspace via workspace membership.

        Args:
            workspace_id: Workspace ID
            status: Optional user status filter
            role_id: Optional role filter
            limit: Maximum results
            offset: Result offset

        Returns:
            List of users
        """
        # Join through WorkspaceMembership (not UserRole, as roles are account-level)
        stmt = select(User).join(
            WorkspaceMembership,
            User.id == WorkspaceMembership.user_id
        ).where(
            and_(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )
        ).distinct()

        if status:
            stmt = stmt.where(User.status == status)

        # If filtering by role, join UserRole
        if role_id:
            stmt = stmt.join(UserRole, User.id == UserRole.user_id).where(
                UserRole.role_id == role_id
            )

        from core_platform.entities.core.role import Role, RolePermission
        stmt = stmt.options(
            selectinload(User.user_roles)
                .selectinload(UserRole.role)
                .selectinload(Role.role_permissions)
                .selectinload(RolePermission.permission),
            selectinload(User.department_memberships).selectinload(DepartmentMembership.department),
            selectinload(User.workspace_memberships).selectinload(WorkspaceMembership.workspace),
        )
        stmt = stmt.limit(limit).offset(offset)
        stmt = stmt.order_by(User.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_users_by_roles_bulk(
        self,
        role_slugs: List[str],
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, List[User]]:
        """
        Batch fetch users for multiple role slugs in a single query.

        This method eliminates N+1 queries when resolving users for multiple workflow steps.

        Args:
            role_slugs: List of role slugs to fetch users for
            account_id: Account ID
            workspace_id: Optional workspace ID to filter by workspace membership

        Returns:
            Dictionary mapping role_slug -> list of users

        Example:
            result = await repo.get_users_by_roles_bulk(['manager', 'vp', 'ceo'], account_id)
            # Returns: {'manager': [user1, user2], 'vp': [user3], 'ceo': [user4]}
        """
        from core_platform.entities.core.rbac import Role

        if not role_slugs:
            return {}

        # Query: Users with any of these roles in the account
        # Returns (role_slug, user) tuples
        stmt = select(Role.slug, User).join(
            UserRole,
            User.id == UserRole.user_id
        ).join(
            Role,
            UserRole.role_id == Role.id
        ).where(
            and_(
                UserRole.account_id == account_id,
                Role.slug.in_(role_slugs),  # ✅ Batch fetch all roles at once
                UserRole.deleted_at.is_(None),
                User.status == 'active'
            )
        ).distinct()

        # If workspace specified, filter by workspace membership
        if workspace_id:
            stmt = stmt.join(
                WorkspaceMembership,
                User.id == WorkspaceMembership.user_id
            ).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )

        stmt = stmt.options(
            selectinload(User.user_roles).selectinload(UserRole.role)
        )

        result = await self.session.execute(stmt)
        rows = result.all()

        # Group users by role slug
        users_by_role: Dict[str, List[User]] = {slug: [] for slug in role_slugs}
        for role_slug, user in rows:
            if role_slug in users_by_role:
                users_by_role[role_slug].append(user)

        return users_by_role

    async def get_users_by_role_slug_and_workspace(
        self,
        role_slug: str,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> List[User]:
        """
        Get users with a specific role slug, optionally filtered by workspace membership.

        Args:
            role_slug: Role slug (e.g., 'manager', 'vp', 'ceo')
            account_id: Account ID
            workspace_id: Optional workspace ID to filter by workspace membership

        Returns:
            List of users with the role (and workspace membership if specified)
        """
        from core_platform.entities.core.rbac import Role

        # Base query: Users with this role in the account
        stmt = select(User).join(
            UserRole,
            User.id == UserRole.user_id
        ).join(
            Role,
            UserRole.role_id == Role.id
        ).where(
            and_(
                UserRole.account_id == account_id,
                Role.slug == role_slug,
                UserRole.deleted_at.is_(None),
                User.status == 'active'
            )
        ).distinct()

        # If workspace specified, filter by workspace membership
        if workspace_id:
            stmt = stmt.join(
                WorkspaceMembership,
                User.id == WorkspaceMembership.user_id
            ).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.status == 'active'
            )

        stmt = stmt.options(
            selectinload(User.user_roles).selectinload(UserRole.role)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create_user(
        self,
        email: str,
        first_name: str,
        last_name: str,
        password_hash: Optional[str] = None,
        username: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        status: str = USER_STATUS_ACTIVE,
        sso_provider: Optional[str] = None,
        sso_id: Optional[str] = None,
        preferences: Optional[Dict[str, Any]] = None,
        notification_settings: Optional[Dict[str, Any]] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> User:
        """
        Create a new user.

        Args:
            email: User email (will be lowercased)
            first_name: First name
            last_name: Last name
            password_hash: Optional password hash (null for SSO users)
            username: Optional username
            display_name: Optional display name
            avatar_url: Optional avatar URL
            status: User status
            sso_provider: Optional SSO provider
            sso_id: Optional SSO ID
            preferences: Optional user preferences
            notification_settings: Optional notification settings
            meta_data: Optional metadata

        Returns:
            Created user
        """
        # Check if email already exists
        existing = await self.get_by_email(email)
        if existing:
            raise ValueError(f"User with email '{email}' already exists")

        user = User(
            email=email.lower(),
            first_name=first_name,
            last_name=last_name,
            password_hash=password_hash,
            display_name=display_name or f"{first_name} {last_name}",
            avatar_url=avatar_url,
            status=status,
            email_verified=False,
            settings=meta_data or {}  # Store meta_data in settings field
        )

        self.session.add(user)
        await self.session.flush()  # Don't commit - let the service manage transactions
        await self.session.refresh(user)

        return user

    async def update_user(
        self,
        user_id: UUID,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        display_name: Optional[str] = None,
        avatar_url: Optional[str] = None,
        username: Optional[str] = None,
        preferences: Optional[Dict[str, Any]] = None,
        notification_settings: Optional[Dict[str, Any]] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Optional[User]:
        """
        Update a user.

        Args:
            user_id: User ID
            first_name: Optional new first name
            last_name: Optional new last name
            display_name: Optional new display name
            avatar_url: Optional new avatar URL
            username: Optional new username
            preferences: Optional new preferences
            notification_settings: Optional new notification settings
            meta_data: Optional new metadata

        Returns:
            Updated user if found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return None

        # Check username uniqueness if changing
        if username and username != user.username:
            existing = await self.get_by_username(username)
            if existing:
                raise ValueError(f"Username '{username}' is already taken")

        if first_name is not None:
            user.first_name = first_name
        if last_name is not None:
            user.last_name = last_name
        if display_name is not None:
            user.display_name = display_name
        if avatar_url is not None:
            user.avatar_url = avatar_url
        if username is not None:
            user.username = username
        if preferences is not None:
            user.preferences = preferences
        if notification_settings is not None:
            user.notification_settings = notification_settings
        if meta_data is not None:
            user.meta_data = meta_data

        user.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_user_status(
        self,
        user_id: UUID,
        status: UserStatus
    ) -> Optional[User]:
        """
        Update user status.

        Args:
            user_id: User ID
            status: New status

        Returns:
            Updated user if found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return None

        user.status = status
        user.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def update_login_info(
        self,
        user_id: UUID,
        login_ip: str,
        reset_failed_attempts: bool = True
    ) -> Optional[User]:
        """
        Update user login information.

        Args:
            user_id: User ID
            login_ip: Login IP address
            reset_failed_attempts: Whether to reset failed login attempts

        Returns:
            Updated user if found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return None

        user.last_login_at = datetime.now(timezone.utc)
        user.last_login_ip = login_ip

        if reset_failed_attempts:
            user.failed_login_attempts = 0
            user.locked_until = None

        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def increment_failed_login(
        self,
        user_id: UUID,
        lock_after_attempts: int = 5,
        lock_duration_minutes: int = 30
    ) -> Optional[User]:
        """
        Increment failed login attempts and optionally lock the account.

        Args:
            user_id: User ID
            lock_after_attempts: Number of attempts before locking
            lock_duration_minutes: Lock duration in minutes

        Returns:
            Updated user if found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return None

        user.failed_login_attempts += 1

        if user.failed_login_attempts >= lock_after_attempts:
            from datetime import timedelta
            user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=lock_duration_minutes)

        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def verify_email(self, user_id: UUID) -> Optional[User]:
        """
        Mark user email as verified.

        Args:
            user_id: User ID

        Returns:
            Updated user if found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return None

        user.email_verified = True
        user.updated_at = datetime.now(timezone.utc)

        await self.session.commit()
        await self.session.refresh(user)

        return user

    async def soft_delete_user(self, user_id: UUID) -> bool:
        """
        Soft delete a user.

        Args:
            user_id: User ID

        Returns:
            True if deleted, False if not found
        """
        # First update status to INACTIVE
        await super().update(user_id, {'status': UserStatus.INACTIVE})
        # Then use base soft delete
        return await super().soft_delete(user_id)

    async def delete(self, user_id: UUID) -> bool:
        """
        Hard delete a user from the database.

        Args:
            user_id: User ID

        Returns:
            True if deleted, False if not found
        """
        # Use base delete for hard delete
        return await super().delete(user_id)

    async def search_users(
        self,
        search_term: Optional[str] = None,
        status: Optional[UserStatus] = None,
        email_verified: Optional[bool] = None,
        sso_provider: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[User]:
        """
        Search users with filters.

        Args:
            search_term: Optional search term for email/name/username
            status: Optional status filter
            email_verified: Optional email verification filter
            sso_provider: Optional SSO provider filter
            limit: Maximum results
            offset: Result offset

        Returns:
            List of matching users
        """
        stmt = select(User).where()

        if search_term:
            search_filter = build_tokenized_search(
                search_term=search_term,
                columns=[User.email, User.first_name, User.last_name, User.display_name],
                match_all=True
            )
            if search_filter is not None:
                stmt = stmt.where(search_filter)

        if status:
            stmt = stmt.where(User.status == status)

        if email_verified is not None:
            stmt = stmt.where(User.email_verified == email_verified)

        stmt = stmt.limit(limit).offset(offset)
        stmt = stmt.order_by(User.created_at.desc())

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_user_stats(self, user_id: UUID) -> Dict[str, Any]:
        """
        Get statistics for a user.

        Args:
            user_id: User ID

        Returns:
            Dictionary with user statistics
        """
        user = await self.get_by_id(user_id)
        if not user:
            return {}

        # Count user roles
        role_count_stmt = select(func.count(UserRole.id)).where(
            UserRole.user_id == user_id
        )
        role_count_result = await self.session.execute(role_count_stmt)
        role_count = role_count_result.scalar() or 0

        # Get accounts user belongs to
        accounts_stmt = select(Account).join(UserRole).where(
            and_(
                UserRole.user_id == user_id,
                UserRole.account_id.isnot(None)
            )
        ).distinct()
        accounts_result = await self.session.execute(accounts_stmt)
        accounts = list(accounts_result.scalars().all())

        # Get workspaces user belongs to
        workspaces_stmt = select(Workspace).join(UserRole).where(
            and_(
                UserRole.user_id == user_id,
                UserRole.workspace_id.isnot(None)
            )
        ).distinct()
        workspaces_result = await self.session.execute(workspaces_stmt)
        workspaces = list(workspaces_result.scalars().all())

        return {
            "user_id": str(user_id),
            "email": user.email,
            "full_name": user.full_name,
            "status": user.status,
            "email_verified": user.email_verified,
            "role_count": role_count,
            "account_count": len(accounts),
            "workspace_count": len(workspaces),
            "accounts": [{"id": str(a.id), "name": a.name} for a in accounts],
            "workspaces": [{"id": str(w.id), "name": w.name} for w in workspaces],
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None
        }

    async def find_by_account_with_pagination(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        status: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> Tuple[List[User], int, int]:
        """
        Get users by account with pagination using BaseRepository pattern.

        Args:
            account_id: Account ID
            page: Page number (1-based)
            page_size: Items per page
            search: Search by name or email
            status: Filter by status
            workspace_id: Filter by workspace

        Returns:
            Tuple of (users, total_count, total_pages)
        """
        # Build filters
        filters = {"account_id": account_id}
        if status:
            filters["status"] = status
        if workspace_id:
            filters["workspace_id"] = workspace_id

        # Use BaseRepository's pagination with account filtering
        # For account-scoped users, we need custom query since it involves UserRole join
        page = max(1, page)
        page_size = max(1, page_size)

        # Build base query with AccountMembership join (account-level access)
        base_stmt = select(User).join(
            AccountMembership, User.id == AccountMembership.user_id
        ).where(
            AccountMembership.account_id == account_id
        ).distinct()

        # Add status filter
        if status:
            base_stmt = base_stmt.where(User.status == status)

        # Workspace filter removed - account-level access only
        # if workspace_id:
        #     base_stmt = base_stmt.where(WorkspaceMembership.workspace_id == workspace_id)

        # Add search filter
        if search:
            search_term = f"%{search.lower()}%"
            base_stmt = base_stmt.where(
                or_(
                    func.lower(User.first_name).contains(search_term),
                    func.lower(User.last_name).contains(search_term),
                    func.lower(User.email).contains(search_term),
                    func.lower(User.display_name).contains(search_term)
                )
            )

        # Count query - should match main query join (AccountMembership, not UserRole)
        count_stmt = select(func.count(func.distinct(User.id))).select_from(
            User.__table__.join(AccountMembership.__table__, User.id == AccountMembership.user_id)
        ).where(AccountMembership.account_id == account_id)

        if status:
            count_stmt = count_stmt.where(User.status == status)
        # Workspace filter removed - account-level access only
        # if workspace_id:
        #     count_stmt = count_stmt.where(...workspace filter...)
        if search:
            search_term = f"%{search.lower()}%"
            count_stmt = count_stmt.where(
                or_(
                    func.lower(User.first_name).contains(search_term),
                    func.lower(User.last_name).contains(search_term),
                    func.lower(User.email).contains(search_term),
                    func.lower(User.display_name).contains(search_term)
                )
            )

        # Execute count
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # Calculate pagination
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        offset = (page - 1) * page_size

        # Execute main query with eager loads for memberships
        base_stmt = base_stmt.options(
            selectinload(User.user_roles).selectinload(UserRole.role),
            selectinload(User.department_memberships).selectinload(DepartmentMembership.department),
            selectinload(User.workspace_memberships).selectinload(WorkspaceMembership.workspace),
        )
        base_stmt = base_stmt.order_by(User.created_at.desc())
        base_stmt = base_stmt.limit(page_size).offset(offset)

        result = await self.session.execute(base_stmt)
        users = list(result.scalars().all())

        return users, total, total_pages

    async def count_by_account(self, account_id: UUID) -> int:
        """
        Count users in an account.

        Args:
            account_id: Account ID

        Returns:
            Number of users in the account
        """
        from core_platform.entities.core.memberships import AccountMembership

        stmt = select(func.count(User.id)).select_from(
            User.join(AccountMembership, User.id == AccountMembership.user_id)
        ).where(
            and_(
                AccountMembership.account_id == account_id,
                User.deleted_at.is_(None)
            )
        )

        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_account_admin(self, account_id: UUID) -> Optional[User]:
        """
        Get the admin user for an account (first user created).

        Args:
            account_id: Account ID

        Returns:
            Admin user or None
        """
        from core_platform.entities.core.memberships import AccountMembership

        stmt = select(User).select_from(
            User.join(AccountMembership, User.id == AccountMembership.user_id)
        ).where(
            and_(
                AccountMembership.account_id == account_id,
                User.deleted_at.is_(None)
            )
        ).order_by(User.created_at.asc()).limit(1)

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_ids(self, user_ids: List[UUID]) -> List[User]:
        """
        Get multiple users by their IDs (batch operation).

        Args:
            user_ids: List of user IDs

        Returns:
            List of User entities
        """
        if not user_ids:
            return []

        stmt = select(User).where(User.id.in_(user_ids))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
