"""
Clean Account Service following auth_service pattern.

Simple, working implementation without complex decorators or service_logger.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories import AccountRepository
from core_platform.repositories import UserRepository
from core_platform.repositories import WorkspaceRepository
from core_platform.repositories import BaseRepository
from core_platform.repositories import RoleRepository, PermissionRepository, UserRoleRepository
from core_platform.services.token_service import TokenService

from core_platform.entities.core.account import Account
from core_platform.entities.core.memberships import AccountMembership
from core_platform.entities.core.rbac import RolePermission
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


    async def create_account_minimal(
        self,
        *,
        email: str,
        password: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        country: Optional[str] = None,
        currency: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Minimal signup: create account (status=SETUP_REQUIRED) and admin user. No workspace created.
        Returns account, user and an access token with basic claims.
        
        Intelligent regional detection: 
        - .in domains -> India (IND, INR, Asia/Kolkata, en-IN)
        - Others -> USA (USA, USD, America/New_York, en-US)
        """
        
        # Intelligent regional setting detection based on email domain
        is_indian_email = email.lower().endswith('.in')
        
        if not country:
            country = "IND" if is_indian_email else "USA"
        if not currency:
            currency = "INR" if is_indian_email else "USD"
        if not timezone:
            timezone = "Asia/Kolkata" if is_indian_email else "America/New_York"
        if not language:
            language = "en-IN" if is_indian_email else "en-US"
        logger.info(f"Minimal signup for email: {email}")

        domain = email.split("@")[-1].lower() if "@" in email else ""
        generic_domains = {
            "gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
            "proton.me", "protonmail.com", "aol.com", "gmx.com", "live.com"
        }
        is_corporate = domain and domain not in generic_domains

        def _sanitize_slug(value: str) -> str:
            import re
            base = re.sub(r"[^a-z0-9-]", "-", value.lower()).strip("-")
            return base or "account"

        if is_corporate:
            base_slug = _sanitize_slug(domain.split(".")[0])
            account_type = "business"
            account_name = base_slug.capitalize()
        else:
            import secrets
            base_slug = f"personal-{secrets.token_hex(3)}"
            account_type = "INDIVIDUAL"
            account_name = "Personal"

        async with async_session() as session:
            account_repo = AccountRepository(session)
            user_repo = UserRepository(session)
            acct_membership_repo = BaseRepository(AccountMembership, session)

            try:
                final_slug = await account_repo.generate_unique_slug(base_slug)

                account = await account_repo.create(
                    name=account_name,
                    display_name=account_name,
                    slug=final_slug,
                    type=account_type,
                    status="trial",  # Start with trial status, setup will be completed later
                    primary_email=email.lower(),
                    country=country or "IND",
                    currency=currency or "INR", 
                    timezone=timezone or "Asia/Kolkata",
                    language=language or "en-IN",
                    subscription_tier="trial",
                    max_workspaces=10,
                    max_users=50,
                    ui_labels={},
                    settings={},
                    config={}
                )

                fn = first_name or email.split("@")[0]
                ln = last_name or ""
                user = await user_repo.create_user(
                    email=email.lower(),
                    first_name=fn,
                    last_name=ln,
                    display_name=f"{fn} {ln}".strip(),
                    status="active",
                    meta_data={"created_as": "account_owner", "account_id": str(account.id)},
                )
                user.set_password(password)
                await user_repo.flush()

                await acct_membership_repo.create(
                    account_id=account.id,
                    user_id=user.id,
                    status=MEMBERSHIP_STATUS_ACTIVE,
                    attributes={"role": "owner", "created_during": "minimal_signup"},
                )

                await session.commit()

                token_service = TokenService()
                access_token = token_service.create_token(
                    user_id=str(user.id),
                    claims={
                        "email": user.email,
                        "account_id": str(account.id),
                        "account_slug": account.slug,
                        "account_status": account.status,
                    },
                )

                return {
                    "account": account,
                    "user": user,
                    "access_token": access_token,
                }

            except IntegrityError as e:
                logger.error(f"Integrity error during minimal signup: {str(e)}")
                await session.rollback()
                if "email" in str(e).lower():
                    raise DuplicateResourceException(f"Email '{email}' is already registered")
                elif "slug" in str(e).lower():
                    raise DuplicateResourceException(f"Account slug '{base_slug}' already exists")
                else:
                    raise DatabaseException(f"Database constraint violation: {str(e.orig)}")
            except Exception as e:
                logger.error(f"Unexpected error during minimal signup: {str(e)}")
                await session.rollback()
                raise DatabaseException(f"Failed to signup: {str(e)}")
    
    async def complete_account_setup(
        self,
        *,
        account_id: UUID,
        user_id: UUID,
        company_name: str,
        slug: str,
        is_admin: bool = True,
        admin_invite_email: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Complete account setup - simplified version that only handles account activation.
        
        This method:
        1. Updates account information (company name and slug)
        2. Handles admin assignment or invitation
        3. Activates the account
        4. Returns updated account and tokens
        
        NO workspace creation - that's handled separately by workspace endpoints.
        """
        logger.info(f"Completing account setup for {account_id}")
        
        async with async_session() as session:
            account_repo = AccountRepository(session)
            user_repo = UserRepository(session)
            role_repo = RoleRepository(session)
            permission_repo = PermissionRepository(session)
            user_role_repo = UserRoleRepository(session)
            
            try:
                # Get account
                account = await account_repo.get_by_id(account_id)
                if not account:
                    raise ResourceNotFoundException("Account not found")
                
                # Update account info
                update_fields = {
                    "name": company_name,
                    "display_name": company_name,
                    "slug": slug,
                    "status": ACCOUNT_STATUS_ACTIVE
                }
                
                # Ensure slug uniqueness
                final_slug = await account_repo.generate_unique_slug(slug)
                update_fields["slug"] = final_slug
                
                # Update account
                account = await account_repo.update_by_id(account_id, **update_fields)
                
                # Seed RBAC permissions and roles
                logger.info(f"Seeding RBAC for account {account_id}")
                
                # Define core permissions for the account
                permissions_data = [
                    # Account management
                    {"key": "account.view", "description": "View account details"},
                    {"key": "account.update", "description": "Update account information"},
                    {"key": "account.delete", "description": "Delete account"},
                    {"key": "account.admin", "description": "Full account administration"},
                    
                    # Workspace management
                    {"key": "workspace.create", "description": "Create new workspaces"},
                    {"key": "workspace.view", "description": "View workspace details"},
                    {"key": "workspace.update", "description": "Update workspace information"},
                    {"key": "workspace.delete", "description": "Delete workspaces"},
                    {"key": "workspace.admin", "description": "Full workspace administration"},
                    
                    # User management
                    {"key": "user.create", "description": "Create new users"},
                    {"key": "user.view", "description": "View user details"},
                    {"key": "user.update", "description": "Update user information"},
                    {"key": "user.delete", "description": "Delete users"},
                    {"key": "user.admin", "description": "Full user administration"},
                    
                    # Role management
                    {"key": "role.create", "description": "Create new roles"},
                    {"key": "role.view", "description": "View role details"},
                    {"key": "role.update", "description": "Update role information"},
                    {"key": "role.delete", "description": "Delete roles"},
                    {"key": "role.assign", "description": "Assign roles to users"},
                    {"key": "role.admin", "description": "Full role administration"},
                ]
                
                # Create permissions
                created_permissions = []
                for perm_data in permissions_data:
                    # Create permission (idempotent - will handle duplicates)
                    try:
                        permission = await permission_repo.create(
                            account_id=account_id,
                            **perm_data
                        )
                        created_permissions.append(permission)
                        logger.debug(f"Created permission: {perm_data['key']}")
                    except IntegrityError:
                        # Permission already exists, fetch it
                        logger.debug(f"Permission already exists: {perm_data['key']}")
                        # For now, skip duplicate permissions
                        continue
                
                # Create Admin role with all permissions
                admin_role = None
                member_role = None
                
                try:
                    admin_role = await role_repo.create(
                        account_id=account_id,
                        name="Admin",
                        slug="admin",
                        description="Full administrative access to the account",
                        is_system=True
                    )
                    logger.info(f"Created Admin role for account {account_id}")
                    
                    # Assign all permissions to Admin role
                    for permission in created_permissions:
                        # Create RolePermission association directly
                        role_permission = RolePermission(
                            role_id=admin_role.id,
                            permission_id=permission.id
                        )
                        session.add(role_permission)
                    logger.info(f"Assigned {len(created_permissions)} permissions to Admin role")
                except IntegrityError:
                    logger.debug("Admin role already exists")
                
                # Create Member role with basic permissions
                try:
                    member_role = await role_repo.create(
                        account_id=account_id,
                        name="Member",
                        slug="member",
                        description="Basic member access",
                        is_system=True
                    )
                    logger.info(f"Created Member role for account {account_id}")
                    
                    # Assign basic permissions to Member role
                    basic_permissions = ["account.view", "workspace.view", "user.view", "role.view"]
                    for perm_name in basic_permissions:
                        permission = next((p for p in created_permissions if p.key == perm_name), None)
                        if permission:
                            # Create RolePermission association directly
                            role_permission = RolePermission(
                                role_id=member_role.id,
                                permission_id=permission.id
                            )
                            session.add(role_permission)
                    logger.info(f"Assigned basic permissions to Member role")
                except IntegrityError:
                    logger.debug("Member role already exists")
                
                # Handle admin assignment or invitation
                admin_info = {}
                if is_admin and admin_role:
                    # Current user is the admin - assign Admin role
                    logger.info(f"Setting user {user_id} as account admin")
                    
                    # Assign Admin role to current user
                    try:
                        await user_role_repo.create(
                            user_id=user_id,
                            role_id=admin_role.id,
                            account_id=account_id
                        )
                        
                        admin_info["admin_user_id"] = str(user_id)
                        admin_info["admin_assigned"] = True
                        admin_info["admin_role_id"] = str(admin_role.id)
                        logger.info(f"Assigned Admin role to user {user_id}")
                    except IntegrityError:
                        logger.debug(f"User {user_id} already has Admin role")
                        admin_info["admin_user_id"] = str(user_id)
                        admin_info["admin_assigned"] = True
                    
                elif admin_invite_email:
                    # Send invitation to the specified admin email
                    logger.info(f"Admin invitation requested for: {admin_invite_email}")
                    # TODO: Implement email invitation logic here
                    # For now, just track the invitation request
                    admin_info["admin_invite_email"] = admin_invite_email
                    admin_info["admin_invitation_sent"] = False  # Will be true when email service is implemented
                    admin_info["message"] = "Admin invitation feature pending implementation"
                
                # Summary of what was created
                rbac_summary = {
                    "permissions_created": len([p for p in created_permissions if p]),
                    "roles_created": 2 if admin_role and member_role else 0,
                    "admin_role_assigned": is_admin
                }
                
                await session.commit()
                
                logger.info(f"Account setup completed: {account.id}")
                
                # Create new token with updated account info
                token_service = TokenService()
                access_token = token_service.create_token(
                    user_id=str(user_id),
                    claims={
                        "email": account.primary_email,
                        "account_id": str(account.id),
                        "account_slug": account.slug,
                        "account_status": account.status,
                    },
                )
                
                return {
                    "account": account,
                    "tokens": {"access_token": access_token},
                    "admin_info": admin_info,
                    "rbac_summary": rbac_summary
                }
                
            except Exception as e:
                logger.error(f"Account setup failed: {e}", exc_info=True)
                await session.rollback()
                raise

    async def enable_finance_domain(
        self,
        *,
        account_id: UUID,
        capex_admin_emails: Optional[List[str]] = None,
        proposal_initiator_emails: Optional[List[str]] = None,
        approver_emails: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Enable finance domain: seed roles/permissions and assign users (idempotent)."""
        async with async_session() as session:
            account_repo = AccountRepository(session)
            perm_repo = PermissionRepository(session)
            role_repo = RoleRepository(session)
            user_repo = UserRepository(session)
            user_role_repo = UserRoleRepository(session)

            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException("Account not found")

            progress: List[Dict[str, Any]] = []

            # Flip settings flag
            settings = account.settings or {}
            domains = settings.get("domains", {})
            domains["finance"] = True
            settings["domains"] = domains
            await account_repo.update_by_id(account_id, settings=settings)
            progress.append({"step": "domain_flag_set", "status": "done", "domain": "finance"})

            # Seed finance permissions
            finance_perms = [
                {"key": "capex.admin"},
                {"key": "capex.read"},
                {"key": "capex.project.create"},
                {"key": "capex.project.read"},
                {"key": "capex.project.update"},
                {"key": "proposal.create"},
                {"key": "proposal.read"},
                {"key": "proposal.update_own"},
                {"key": "proposal.submit"},
                {"key": "proposal.read_assigned"},
                {"key": "proposal.approve"},
                {"key": "proposal.reject"},
            ]
            await perm_repo.bulk_create_permissions(finance_perms)
            progress.append({"step": "finance_permissions_seeded", "status": "done", "count": len(finance_perms)})

            import sqlalchemy as sa
            async def _ensure_role(slug: str, name: str, perm_keys: List[str]) -> UUID:
                existing = await role_repo.get_by_slug(slug, account_id)
                if existing:
                    role_id = existing.id
                else:
                    role = await role_repo.create(account_id=account_id, name=name, slug=slug, description=f"{name} role")
                    role_id = role.id
                res = await session.execute(sa.select(perm_repo.model).where(perm_repo.model.key.in_(perm_keys)))
                for p in res.scalars().all():
                    await role_repo.add_permission(role_id, p.id)
                return role_id

            capex_admin_role = await _ensure_role(
                "capex_admin", "Capex Admin",
                [
                    "capex.admin", "capex.read", "capex.project.create", "capex.project.read", "capex.project.update",
                    "proposal.create", "proposal.read", "proposal.submit", "proposal.update_own",
                ],
            )
            proposal_initiator_role = await _ensure_role(
                "proposal_initiator", "Proposal Initiator",
                ["proposal.create", "proposal.read", "proposal.update_own", "proposal.submit"],
            )
            approver_role = await _ensure_role(
                "approver", "Approver",
                ["proposal.read_assigned", "proposal.approve", "proposal.reject"],
            )

            roles_seeded = ["capex_admin", "proposal_initiator", "approver"]
            progress.append({"step": "finance_roles_seeded", "status": "done", "roles": roles_seeded})

            # Assign users by email if provided (account-scoped)
            async def _assign_emails(emails: Optional[List[str]], role_id: UUID):
                if not emails:
                    return
                for email in emails:
                    e = (email or "").strip().lower()
                    if not e:
                        continue
                    user = await user_repo.get_by_email(e)
                    if not user:
                        user = await user_repo.create_user(
                            email=e,
                            first_name=e.split("@")[0],
                            last_name="",
                            status="active",
                            meta_data={"created_as": "domain_seed", "account_id": str(account_id)},
                        )
                    await user_role_repo.assign_role(user_id=user.id, role_id=role_id, account_id=account_id)

            assigned_counts = {"capex_admin": 0, "proposal_initiator": 0, "approver": 0}
            before = 0
            if capex_admin_emails:
                await _assign_emails(capex_admin_emails, capex_admin_role)
                assigned_counts["capex_admin"] = len([e for e in (capex_admin_emails or []) if (e or "").strip()])
            if proposal_initiator_emails:
                await _assign_emails(proposal_initiator_emails, proposal_initiator_role)
                assigned_counts["proposal_initiator"] = len([e for e in (proposal_initiator_emails or []) if (e or "").strip()])
            if approver_emails:
                await _assign_emails(approver_emails, approver_role)
                assigned_counts["approver"] = len([e for e in (approver_emails or []) if (e or "").strip()])
            progress.append({"step": "finance_assignments", "status": "done", "assigned": assigned_counts})

            await session.commit()
            return {"domain": "finance", "enabled": True, "roles_seeded": roles_seeded, "progress": progress}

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
                updated_account = await account_repo.update_by_id(account_id, **update_data)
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
    # List & Detail Methods
    # ========================================================================
    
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
            logger.info(f"Retrieved {len(accounts)} accounts")
            return accounts
        except Exception as e:
            logger.error(f"Error listing accounts: {e}", exc_info=True)
            raise DatabaseException(f"Failed to list accounts: {str(e)}")
    
    async def get_account_with_stats(self, *, account_id: UUID) -> Dict[str, Any]:
        """
        Get account details with user and workspace statistics.
        
        Args:
            account_id: UUID of the account to retrieve
            
        Returns:
            Dict containing account entity and statistics
        """
        logger.debug(f"Getting account with stats: {account_id}")
        
        try:
            account_repo = AccountRepository(self.session)
            user_repo = UserRepository(self.session)
            workspace_repo = WorkspaceRepository(self.session)
            
            # Get the account
            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException(f"Account with ID {account_id} not found")
            
            # Get statistics
            user_count = await user_repo.count_by_account(account_id)
            workspace_count = await workspace_repo.count_by_account(account_id)
            
            logger.info(f"Retrieved account {account.name} with {user_count} users and {workspace_count} workspaces")
            
            return {
                "account": account,
                "user_count": user_count,
                "workspace_count": workspace_count
            }
            
        except ResourceNotFoundException:
            # Re-raise as is
            raise
        except Exception as e:
            logger.error(f"Error getting account with stats: {e}", exc_info=True)
            raise DatabaseException(f"Failed to get account details: {str(e)}")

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

