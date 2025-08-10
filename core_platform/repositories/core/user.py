"""
User Repository - Data access layer for user entities
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from core_platform.entities.core import User, UserStatus, UserRole, Account, Workspace


class UserRepository:
    """Repository for user data operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_by_id(self, user_id: UUID) -> Optional[User]:
        """
        Get user by ID.
        
        Args:
            user_id: User ID
            
        Returns:
            User if found, None otherwise
        """
        stmt = select(User).where(
            and_(
                User.id == user_id,
                User.deleted_at.is_(None)
            )
        ).options(selectinload(User.user_roles))
        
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
        stmt = select(User).where(
            and_(
                User.email == email.lower(),
                User.deleted_at.is_(None)
            )
        ).options(selectinload(User.user_roles))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_username(self, username: str) -> Optional[User]:
        """
        Get user by username.
        
        Args:
            username: Username
            
        Returns:
            User if found, None otherwise
        """
        stmt = select(User).where(
            and_(
                User.username == username,
                User.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_sso(self, provider: str, sso_id: str) -> Optional[User]:
        """
        Get user by SSO provider and ID.
        
        Args:
            provider: SSO provider name
            sso_id: SSO user ID
            
        Returns:
            User if found, None otherwise
        """
        stmt = select(User).where(
            and_(
                User.sso_provider == provider,
                User.sso_id == sso_id,
                User.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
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
                UserRole.account_id == account_id,
                User.deleted_at.is_(None)
            )
        ).distinct()
        
        if status:
            stmt = stmt.where(User.status == status)
        
        if role_id:
            stmt = stmt.where(UserRole.role_id == role_id)
        
        stmt = stmt.options(selectinload(User.user_roles))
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
        Get all users in a workspace.
        
        Args:
            workspace_id: Workspace ID
            status: Optional user status filter
            role_id: Optional role filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of users
        """
        stmt = select(User).join(UserRole).where(
            and_(
                UserRole.workspace_id == workspace_id,
                User.deleted_at.is_(None)
            )
        ).distinct()
        
        if status:
            stmt = stmt.where(User.status == status)
        
        if role_id:
            stmt = stmt.where(UserRole.role_id == role_id)
        
        stmt = stmt.options(selectinload(User.user_roles))
        stmt = stmt.limit(limit).offset(offset)
        stmt = stmt.order_by(User.created_at.desc())
        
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
        status: UserStatus = UserStatus.PENDING,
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
        
        # Check if username already exists
        if username:
            existing_username = await self.get_by_username(username)
            if existing_username:
                raise ValueError(f"Username '{username}' is already taken")
        
        user = User(
            email=email.lower(),
            first_name=first_name,
            last_name=last_name,
            password_hash=password_hash,
            username=username,
            display_name=display_name or f"{first_name} {last_name}",
            avatar_url=avatar_url,
            status=status,
            sso_provider=sso_provider,
            sso_id=sso_id,
            preferences=preferences or {},
            notification_settings=notification_settings or {},
            meta_data=meta_data or {}
        )
        
        self.session.add(user)
        await self.session.commit()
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
        user = await self.get_by_id(user_id)
        if not user:
            return False
        
        user.deleted_at = datetime.now(timezone.utc)
        user.status = UserStatus.INACTIVE
        
        await self.session.commit()
        
        return True
    
    async def delete(self, user_id: UUID) -> bool:
        """
        Hard delete a user from the database.
        
        Args:
            user_id: User ID
            
        Returns:
            True if deleted, False if not found
        """
        user = await self.get_by_id(user_id)
        if not user:
            return False
        
        await self.session.delete(user)
        await self.session.commit()
        
        return True
    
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
        stmt = select(User).where(User.deleted_at.is_(None))
        
        if search_term:
            search_pattern = f"%{search_term}%"
            stmt = stmt.where(
                or_(
                    User.email.ilike(search_pattern),
                    User.username.ilike(search_pattern),
                    User.first_name.ilike(search_pattern),
                    User.last_name.ilike(search_pattern),
                    User.display_name.ilike(search_pattern)
                )
            )
        
        if status:
            stmt = stmt.where(User.status == status)
        
        if email_verified is not None:
            stmt = stmt.where(User.email_verified == email_verified)
        
        if sso_provider:
            stmt = stmt.where(User.sso_provider == sso_provider)
        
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