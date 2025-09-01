"""
Clean Account Service following auth_service pattern.

Simple, working implementation without complex decorators or service_logger.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, Tuple
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import AccountRepository
from core_platform.repositories import UserRepository
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import BaseRepository

from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership, WorkspaceMembership
from core_platform.constants import (
    ACCOUNT_TYPE_BUSINESS,
    ACCOUNT_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_ACTIVE
)

from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException
)

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService

logger = get_logger(__name__)


class AccountService(BaseService):
    """Clean Account Service following auth_service patterns."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
    
    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "AccountService"

    async def create_account_with_admin(
        self,
        *,
        account_data: Dict[str, Any],
        admin_email: str,
        admin_first_name: str,
        admin_last_name: str,
        admin_password: Optional[str] = None,
        default_workspace_name: Optional[str] = None,
        request_id: Optional[str] = None,
    ) -> Tuple[Account, UUID, UUID, Optional[str]]:
        """Create account with admin user - clean implementation."""
        
        logger.info(f"Creating account: {account_data.get('name')} with admin: {admin_email}")
        
        # Validate inputs
        account_name = account_data.get("name")
        if not account_name:
            logger.warning("Account creation failed: missing account name")
            raise ValidationException("Account name is required")
        
        display_name = account_data.get("display_name") or account_name
        
        async with async_session() as session:
            # Initialize repositories
            account_repo = AccountRepository(session)
            user_repo = UserRepository(session)
            workspace_repo = WorkspaceRepository(session)
            acct_membership_repo = BaseRepository(AccountMembership, session)
            ws_membership_repo = BaseRepository(WorkspaceMembership, session)
            
            try:
                # Generate unique slug
                requested_slug = (account_data.get("slug") or account_name).strip()
                final_slug = await account_repo.generate_unique_slug(requested_slug)
                logger.info(f"Generated slug: {final_slug}")
                
                # Check for duplicate email
                if await user_repo.exists_by_email(admin_email):
                    logger.warning(f"Duplicate email detected: {admin_email}")
                    raise DuplicateResourceException(f"User with email '{admin_email}' already exists")
                
                # Generate temporary password if needed
                temp_password = None
                if not admin_password:
                    temp_password = self._generate_temporary_password()
                    admin_password = temp_password
                    logger.info("Generated temporary password for admin user")
                
                # Create Account
                logger.info(f"Creating account: {account_name}")
                account = await account_repo.create(
                    name=account_name,
                    display_name=display_name,
                    slug=final_slug,
                    description=account_data.get("description"),
                    type=(account_data.get("type") or ACCOUNT_TYPE_BUSINESS),
                    status=ACCOUNT_STATUS_ACTIVE,
                    primary_email=account_data.get("primary_email", admin_email),
                    primary_phone=account_data.get("primary_phone"),
                    country=account_data.get("country", "IND"),
                    currency=account_data.get("currency", "INR"),
                    timezone=account_data.get("timezone", "Asia/Kolkata"),
                    language=account_data.get("language", "en-IN"),
                    subscription_tier=account_data.get("subscription_tier", "trial"),
                    max_workspaces=account_data.get("max_workspaces", 10),
                    max_users=account_data.get("max_users", 50),
                    ui_labels=account_data.get("ui_labels") or {},
                    settings=account_data.get("settings") or {},
                    config=account_data.get("metadata") or {},
                )
                logger.info(f"Account created: {account.id}")
                
                # Create Default Workspace
                ws_name = default_workspace_name or "Default"
                ws_slug = await self._unique_workspace_slug(workspace_repo, account.id, ws_name)
                logger.info(f"Creating default workspace: {ws_name}")
                
                workspace = await workspace_repo.create(
                    account_id=account.id,
                    name=ws_name,
                    slug=ws_slug,
                    description="Default workspace",
                    is_default=True,
                )
                logger.info(f"Workspace created: {workspace.id}")
                
                # Create Admin User
                logger.info(f"Creating admin user: {admin_email}")
                user = await user_repo.create_user(
                    email=admin_email.lower(),
                    first_name=admin_first_name,
                    last_name=admin_last_name,
                    display_name=f"{admin_first_name} {admin_last_name}",
                    status="active",
                    meta_data={"created_as": "account_admin", "account_id": str(account.id)},
                )
                
                if admin_password:
                    user.set_password(admin_password)
                    await user_repo.flush()
                
                logger.info(f"Admin user created: {user.id}")
                
                # Create Account Membership
                logger.info("Creating account membership")
                await acct_membership_repo.create(
                    account_id=account.id,
                    user_id=user.id,
                    status=MEMBERSHIP_STATUS_ACTIVE,
                    attributes={
                        "role": "admin",
                        "created_during": "account_signup"
                    },
                )
                
                # Create Workspace Membership
                logger.info("Creating workspace membership")
                await ws_membership_repo.create(
                    workspace_id=workspace.id,
                    user_id=user.id,
                    status=MEMBERSHIP_STATUS_ACTIVE,
                    attributes={
                        "role": "admin",
                        "created_during": "account_signup"
                    },
                )
                
                # Commit all changes
                await session.commit()
                
                logger.info(f"Account creation completed successfully: {account.name}")
                return account, workspace.id, user.id, temp_password
            
            except IntegrityError as e:
                logger.error(f"Integrity error during account creation: {str(e)}")
                await session.rollback()
                
                if "email" in str(e).lower():
                    raise DuplicateResourceException(f"Email '{admin_email}' is already registered")
                elif "slug" in str(e).lower():
                    raise DuplicateResourceException(f"Account slug '{final_slug}' already exists")
                else:
                    raise DatabaseException(f"Database constraint violation: {str(e.orig)}")
            
            except Exception as e:
                logger.error(f"Unexpected error during account creation: {str(e)}")
                await session.rollback()
                raise DatabaseException(f"Failed to create account: {str(e)}")

    # ========================================================================
    # CRUD Operations
    # ========================================================================
    
    async def get_account(self, account_id: UUID) -> Optional[Account]:
        """
        Get account by ID.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Account or None if not found
        """
        logger.debug(f"Getting account: {account_id}")
        
        try:
            account_repo = AccountRepository(self.session)
            account = await account_repo.get_by_id(account_id)
            
            if account:
                logger.debug(f"Account found: {account.name}")
            else:
                logger.warning(f"Account not found: {account_id}")
            
            return account
            
        except Exception as e:
            logger.error(f"Error retrieving account {account_id}: {e}", exc_info=True)
            return None
    
    async def get_account_by_slug(self, slug: str) -> Optional[Account]:
        """
        Get account by slug.
        
        Args:
            slug: Account slug
            
        Returns:
            Account or None if not found
        """
        logger.debug(f"Getting account by slug: {slug}")
        
        try:
            account_repo = AccountRepository(self.session)
            account = await account_repo.get_by_slug(slug)
            
            if account:
                logger.debug(f"Account found: {account.name}")
            else:
                logger.warning(f"Account not found with slug: {slug}")
            
            return account
            
        except Exception as e:
            logger.error(f"Error retrieving account by slug {slug}: {e}", exc_info=True)
            return None
    
    async def list_accounts(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Account]:
        """
        List accounts with pagination and filtering.
        
        Args:
            limit: Maximum number of accounts to return
            offset: Number of accounts to skip
            search: Search term for name or slug
            status: Filter by account status
            
        Returns:
            List of accounts
        """
        logger.debug(f"Listing accounts (limit={limit}, offset={offset})")
        
        try:
            account_repo = AccountRepository(self.session)
            accounts = await account_repo.find_with_filters(
                limit=limit,
                offset=offset,
                search=search,
                status=status
            )
            
            logger.debug(f"Found {len(accounts)} accounts")
            return accounts
            
        except Exception as e:
            logger.error(f"Error listing accounts: {e}", exc_info=True)
            return []
    
    async def update_account(
        self,
        account_id: UUID,
        *,
        name: Optional[str] = None,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        settings: Optional[Dict[str, Any]] = None,
        ui_labels: Optional[Dict[str, Any]] = None
    ) -> Optional[Account]:
        """
        Update account details.
        
        Args:
            account_id: Account to update
            name: New account name
            display_name: New display name
            description: New description
            settings: Updated settings (merged with existing)
            ui_labels: Updated UI labels (merged with existing)
            
        Returns:
            Updated account or None if not found
        """
        logger.info(f"Updating account: {account_id}")
        
        try:
            account_repo = AccountRepository(self.session)
            account = await account_repo.get_by_id(account_id)
            
            if not account:
                logger.warning(f"Account not found for update: {account_id}")
                return None
            
            # Prepare update data
            update_data = {}
            if name is not None:
                update_data["name"] = name
            if display_name is not None:
                update_data["display_name"] = display_name
            if description is not None:
                update_data["description"] = description
            
            # Merge settings and ui_labels with existing
            if settings is not None:
                current_settings = account.settings or {}
                current_settings.update(settings)
                update_data["settings"] = current_settings
            
            if ui_labels is not None:
                current_ui_labels = account.ui_labels or {}
                current_ui_labels.update(ui_labels)
                update_data["ui_labels"] = current_ui_labels
            
            if update_data:
                updated_account = await account_repo.update(account_id, **update_data)
                await self.session.commit()
                
                logger.info(f"Account updated successfully: {account_id}")
                return updated_account
            
            return account
            
        except Exception as e:
            logger.error(f"Error updating account {account_id}: {e}", exc_info=True)
            await self.session.rollback()
            return None
    
    async def delete_account(
        self,
        account_id: UUID,
        *,
        soft_delete: bool = True,
        reason: str = "Account deleted by user"
    ) -> bool:
        """
        Delete account (soft delete by default).
        
        Args:
            account_id: Account to delete
            soft_delete: Whether to soft delete (default) or hard delete
            reason: Reason for deletion
            
        Returns:
            True if deleted successfully
        """
        logger.info(f"Deleting account: {account_id} (soft_delete={soft_delete})")
        
        try:
            account_repo = AccountRepository(self.session)
            
            if soft_delete:
                success = await account_repo.soft_delete(account_id, reason=reason)
            else:
                success = await account_repo.hard_delete(account_id)
            
            if success:
                await self.session.commit()
                logger.info(f"Account deleted successfully: {account_id}")
            else:
                logger.warning(f"Account not found for deletion: {account_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error deleting account {account_id}: {e}", exc_info=True)
            await self.session.rollback()
            return False
    
    async def check_slug_availability(self, slug: str) -> Tuple[bool, List[str]]:
        """
        Check if a slug is available and provide suggestions if not.
        
        Args:
            slug: The slug to check
            
        Returns:
            Tuple of (is_available, suggestions)
        """
        logger.debug(f"Checking slug availability: {slug}")
        
        try:
            account_repo = AccountRepository(self.session)
            existing = await account_repo.get_by_slug(slug)
            is_available = existing is None
            
            suggestions = []
            if not is_available:
                # Generate suggestions
                import random
                base_slug = slug.rstrip('-0123456789')  # Remove trailing numbers
                suggestions = [
                    f"{base_slug}-{random.randint(100, 999)}",
                    f"{base_slug}-2025",
                    f"{base_slug}-corp",
                    f"{base_slug}-inc",
                    f"{base_slug}-llc"
                ]
                
                # Check which suggestions are actually available
                available_suggestions = []
                for suggestion in suggestions:
                    if await account_repo.get_by_slug(suggestion) is None:
                        available_suggestions.append(suggestion)
                        if len(available_suggestions) >= 3:
                            break
                suggestions = available_suggestions
            
            logger.debug(f"Slug '{slug}' available: {is_available}, suggestions: {len(suggestions)}")
            return is_available, suggestions
            
        except Exception as e:
            logger.error(f"Error checking slug availability: {e}", exc_info=True)
            return False, []
    
    # ========================================================================
    # Helper Methods
    # ========================================================================
    
    def _generate_temporary_password(self, length: int = 12) -> str:
        """Generate a secure temporary password."""
        import secrets
        import string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        password = ''.join(secrets.choice(alphabet) for _ in range(length))
        logger.debug("Generated temporary password")
        return password

    async def _unique_workspace_slug(
        self,
        ws_repo: WorkspaceRepository,
        account_id: UUID,
        base_name: str
    ) -> str:
        """Generate unique workspace slug."""
        import re
        base = re.sub(r"[^a-z0-9-]", "-", base_name.lower()).strip("-")
        candidate = base or "default"
        
        if not await ws_repo.exists_by_slug(account_id, candidate):
            return candidate
        
        # Try numeric suffixes
        for i in range(1, 11):
            cand = f"{candidate}-{i}"
            if not await ws_repo.exists_by_slug(account_id, cand):
                logger.debug(f"Generated unique workspace slug: {cand}")
                return cand
        
        # Fallback to timestamp
        from datetime import datetime, timezone
        slug = f"{candidate}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        logger.debug(f"Generated timestamp-based workspace slug: {slug}")
        return slug