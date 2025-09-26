"""
Streamlined Account Service following clean architecture principles.

Only contains essential methods needed for end-to-end testing:
- Public signup (create_account_minimal)
- Account setup (complete_account_setup)
- Domain enabling (enable_finance_domain)
- Basic CRUD operations (get, update, list)

Uses services instead of repositories for cross-domain operations.
"""

from __future__ import annotations
from typing import Optional, Dict, Any, List, TYPE_CHECKING
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories import AccountRepository

if TYPE_CHECKING:
    from core_platform.repositories.core.workspace import WorkspaceRepository
    from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
    from core_platform.repositories.core.role import RoleRepository
    from core_platform.repositories.core.account_membership import AccountMembershipRepository
from core_platform.services.token_service import TokenService
from core_platform.auth.core.token_helpers import create_refresh_token

from core_platform.entities.core.account import Account
from core_platform.constants import (
    ACCOUNT_STATUS_ACTIVE
)

from core_platform.exceptions.business import (
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException
)
from core_platform.services.error_codes import (
    ErrorCode,
    get_error_metadata
)

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService

logger = get_logger(__name__)


class AccountService(BaseService):
    """Streamlined Account Service using clean architecture principles."""

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        # Dependency injection for repositories
        account_repo: Optional['AccountRepository'] = None,
        workspace_repo: Optional['WorkspaceRepository'] = None,
        workspace_membership_repo: Optional['WorkspaceMembershipRepository'] = None,
        role_repo: Optional['RoleRepository'] = None,
        account_membership_repo: Optional['AccountMembershipRepository'] = None
    ):
        """Initialize AccountService with optional repository dependencies.

        Args:
            session: Database session
            current_user_id: Current user ID for audit
            request_id: Request ID for tracing
            session_id: Session ID for tracking
            account_repo: Injected AccountRepository (optional)
            workspace_repo: Injected WorkspaceRepository (optional)
            workspace_membership_repo: Injected WorkspaceMembershipRepository (optional)
            role_repo: Injected RoleRepository (optional)
            account_membership_repo: Injected AccountMembershipRepository (optional)
        """
        super().__init__(session, current_user_id, request_id, session_id)

        # Store injected repositories as private members
        self._account_repo = account_repo
        self._workspace_repo = workspace_repo
        self._workspace_membership_repo = workspace_membership_repo
        self._role_repo = role_repo
        self._account_membership_repo = account_membership_repo

    async def _get_account_repo(self) -> 'AccountRepository':
        """Get or create AccountRepository."""
        if not self._account_repo:
            session = await self.get_session()
            self._account_repo = AccountRepository(session)
        return self._account_repo

    async def _get_workspace_repo(self) -> 'WorkspaceRepository':
        """Get or create WorkspaceRepository."""
        if not self._workspace_repo:
            session = await self.get_session()
            from core_platform.repositories.core.workspace import WorkspaceRepository
            self._workspace_repo = WorkspaceRepository(session)
        return self._workspace_repo

    async def _get_workspace_membership_repo(self) -> 'WorkspaceMembershipRepository':
        """Get or create WorkspaceMembershipRepository."""
        if not self._workspace_membership_repo:
            session = await self.get_session()
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            self._workspace_membership_repo = WorkspaceMembershipRepository(session)
        return self._workspace_membership_repo

    async def _get_role_repo(self) -> 'RoleRepository':
        """Get or create RoleRepository."""
        if not self._role_repo:
            session = await self.get_session()
            from core_platform.repositories.core.role import RoleRepository
            self._role_repo = RoleRepository(session)
        return self._role_repo

    async def _get_account_membership_repo(self) -> 'AccountMembershipRepository':
        """Get or create AccountMembershipRepository."""
        if not self._account_membership_repo:
            session = await self.get_session()
            from core_platform.repositories.core.account_membership import AccountMembershipRepository
            self._account_membership_repo = AccountMembershipRepository(session)
        return self._account_membership_repo

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "AccountService"

    # ========================================================================
    # HELPER METHODS
    # ========================================================================
    async def _has_existing_account_admin(self, account_id: UUID) -> bool:
        """
        Check if there's already an account admin for this account.
        Uses UserRoleService with a fresh database session to ensure we see committed data.

        Args:
            account_id: The account ID to check

        Returns:
            True if account admin already exists, False otherwise
        """
        try:
            # Use a fresh session to see committed data
            from core_platform.db.async_session import get_async_session
            from core_platform.repositories.core.role import RoleRepository
            from core_platform.services.core.user_role_service import UserRoleService

            async for fresh_session in get_async_session():
                try:
                    # Get the account-admin role for this account
                    from core_platform.repositories.core.role import RoleRepository
                    role_repo = RoleRepository(fresh_session)
                    admin_role = await role_repo.get_by_slug("account_admin", account_id)

                    if not admin_role:
                        logger.info(f"No account-admin role found for account {account_id}")
                        return False

                    # Use UserRoleService to check if any users have this role
                    user_role_service = UserRoleService(fresh_session)
                    logger.info(f"Checking for users with role_id={admin_role.id} in account={account_id}")

                    result = await user_role_service.get_role_users(
                        role_id=admin_role.id,
                        account_id=account_id,
                        page=1,
                        page_size=1  # We just need to know if at least one exists
                    )

                    if result.success and result.data:
                        admin_users = result.data.get("users", [])
                        total_count = result.data.get("total", 0)

                        has_admin = total_count > 0
                        if has_admin:
                            logger.info(f"✅ Account {account_id} already has {total_count} account admin(s)")
                            for admin_user in admin_users[:3]:  # Show first 3 admins
                                logger.info(f"  - Admin user: {admin_user.get('email', 'unknown')}")
                        else:
                            logger.info(f"❌ No account admins found for account {account_id}")

                        return has_admin
                    else:
                        logger.warning(
                            "Failed to get role users",
                            extra={
                                'account_id': str(account_id),
                                'role_id': str(admin_role.id) if admin_role else None,
                                'error': result.errors if result and hasattr(result, 'errors') else 'Unknown error'
                            }
                        )
                        return False

                finally:
                    await fresh_session.close()

            # Should never reach here but return False as default
            return False

        except Exception as e:
            error_metadata = get_error_metadata(
                ErrorCode.SYSTEM_ERROR,
                context={
                    'operation': 'check_existing_account_admin',
                    'account_id': str(account_id),
                    'exception_type': type(e).__name__
                },
                details=str(e)
            )
            logger.error(
                "Error checking for existing account admin",
                exc_info=True,
                extra=error_metadata
            )
            # In case of error, assume no admin exists (safer to assign than not)
            return False

    # ========================================================================
    # PUBLIC SIGNUP - Creates account and admin user (minimal setup)
    # ========================================================================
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
        Minimal signup: create account (status=trial) and user.

        Note: Admin role is automatically assigned to the first user in an account,
              subsequent users get member role.

        Returns account, user and an access token with basic claims.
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

        logger.info(f"=== STARTING MINIMAL SIGNUP for {email} ===")
        logger.info(f"Signup parameters: country={country}, timezone={timezone}")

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
            account_type = "individual"  # Fixed: lowercase for enum
            account_name = "Personal"

        try:
            logger.info(f"Checking for existing account with base slug: {base_slug}")
            session = await self.get_session()
            account_repo = await self._get_account_repo()

            # Check if account already exists with this slug or similar
            existing_account = await account_repo.get_by_slug(base_slug)
            account = None
            similar_accounts = []

            if existing_account:
                logger.info(
                    "Account already exists",
                    extra={
                        'slug': base_slug,
                        'account_id': str(existing_account.id),
                        'status': existing_account.status
                    }
                )
                account = existing_account
            else:
                # Also check for numbered variations (e.g., company-1, company-2)
                # Use repository method to find similar accounts
                similar_accounts = await account_repo.find_similar_slugs(base_slug)

                if similar_accounts:
                    # Use the first matching account (usually the primary one)
                    account = similar_accounts[0]
                    logger.info(f"Found similar account with slug: {account.slug}, using it instead of creating new")
                else:
                    logger.info(f"No existing account found, creating new account with base slug: {base_slug}")

            # Import services for cross-domain operations
            from core_platform.services.core.user_service import UserService


            # Only create account if it doesn't exist
            if not existing_account and not similar_accounts:
                final_slug = await account_repo.generate_unique_slug(base_slug)
                logger.info(f"Generated unique slug: {final_slug}")

                account = await account_repo.create(
                    name=account_name,
                    display_name=account_name,
                    slug=final_slug,
                    type=account_type,
                    status="trial",  # Start with trial status
                    primary_email=email.lower(),
                    country=country,
                    currency=currency,
                    timezone=timezone,
                    language=language,
                    subscription_tier="trial",
                    max_workspaces=10,
                    max_users=50,
                    ui_labels={},
                    settings={},
                    config={}
                )
                logger.info(f"✅ Account created successfully: ID={account.id}, slug={account.slug}")

            # Use UserService for user creation
            logger.info(f"Creating user for email: {email}")
            user_service = UserService(self.session)
            fn = first_name or email.split("@")[0]
            ln = last_name or ""

            # create_user returns a tuple of (user, temp_password)
            user, temp_password = await user_service.create_user(

                self.session,
                email=email.lower(),
                first_name=fn,
                last_name=ln,
                password=password,
                account_id=account.id,
                workspace_ids=None,
                role_slug=None
            )
            logger.info(f"✅ User created successfully: ID={user.id}, email={user.email}")

            # Conditionally create workspace based on account type
            default_workspace = None
            membership_repo = None

            if account.type == "individual":
                # For individual accounts: auto-create Personal workspace
                logger.info(f"Individual account detected, creating Personal workspace for {account.slug}")

                from core_platform.services.core.workspace_service import WorkspaceService
                workspace_service = WorkspaceService(self.session)
                workspace_repo = await self._get_workspace_repo()
                membership_repo = await self._get_workspace_membership_repo()

                workspace_slug = "personal"

                # Check if personal workspace already exists for this account (using repository)
                default_workspace = await workspace_repo.get_by_slug(workspace_slug, account.id)

                if default_workspace:
                    logger.info(f"Personal workspace already exists for account {account.slug}: ID={default_workspace.id}")
                else:
                    logger.info(f"Creating Personal workspace for individual account {account.slug}")
                    default_workspace = await workspace_service.create_workspace(
                        account_id=account.id,
                        name="Personal",
                        slug=workspace_slug,
                        description="Your personal workspace",
                        is_default=True,
                        settings={"iq_modules": ["knowledge"]}  # Enable KnowledgeIQ for starter experience
                    )
                    logger.info(f"✅ Personal workspace created: ID={default_workspace.id}, slug={default_workspace.slug}")
            else:
                # Enterprise/Business accounts: no default workspace
                logger.info(f"Enterprise account detected ({account.type}), skipping default workspace creation")

            # Only add membership if workspace was created
            if default_workspace and membership_repo:
                # Check if user is already a member of the workspace (using repository)
                is_member = await membership_repo.exists(default_workspace.id, user.id)

                if not is_member:
                    # Determine role: First user in account gets admin, others get member
                    # Check if there are existing members in this workspace BEFORE adding this user
                    existing_members_count = await membership_repo.count_users(default_workspace.id, active_only=False)

                    # If no existing members, this is the first user - make them admin
                    # Otherwise, make them a regular member
                    user_role = "admin" if existing_members_count == 0 else "member"

                    # Add user to the default workspace (using repository)
                    await membership_repo.add(
                        workspace_id=default_workspace.id,
                        user_id=user.id,
                        status="active",
                        meta={"role": user_role},
                        created_by=user.id
                    )
                    logger.info(f"✅ User added to workspace with role: {user_role} (existing members before: {existing_members_count})")
                else:
                    logger.info(f"User already a member of workspace")


            await self.session.commit()
            logger.info(f"✅ Database transaction committed successfully")

            # For minimal signup, we don't assign any roles yet
            # Roles will be assigned later through proper role management
            user_roles = []
            user_permissions = []

            logger.info(f"User roles for token: {user_roles}")
            logger.info(f"User permissions for token: {user_permissions[:5]}...")  # Log first 5 for brevity

            token_service = TokenService()

            # Build claims based on whether workspace was created
            token_claims = {
                "email": user.email,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "account_status": account.status,
                "roles": user_roles,
                "permissions": user_permissions,
            }

            # Only include workspace info if one was created
            if default_workspace:
                token_claims["workspace_id"] = str(default_workspace.id)
                token_claims["workspace_slug"] = default_workspace.slug

            access_token = token_service.create_token(
                user_id=str(user.id),
                claims=token_claims,
            )

            # Create refresh token
            user_email = user.email if user else ""
            refresh_token = create_refresh_token(
                user_id=str(user.id),
                email=user_email,
                username=user_email,  # Using email as username
                roles=user_roles
            )

            logger.info(f"=== SIGNUP COMPLETED SUCCESSFULLY ===")
            logger.info(f"Account: {account.slug} (ID: {account.id})")
            logger.info(f"User: {user.email} (ID: {user.id})")

            return {
                "account": account,
                "user": user,
                "workspace": default_workspace,  # Include the created workspace
                "access_token": access_token,
                "refresh_token": refresh_token,
                "roles": user_roles,
                "permissions": user_permissions,
            }

        except IntegrityError as e:
            logger.error(f"Integrity error during minimal signup: {str(e)}")
            await self.session.rollback()
            if "email" in str(e).lower():
                raise DuplicateResourceException(f"Email '{email}' is already registered")
            elif "slug" in str(e).lower():
                raise DuplicateResourceException(f"Account slug '{base_slug}' already exists")
            else:
                raise DatabaseException(f"Database constraint violation: {str(e.orig)}")
        except Exception as e:
            logger.error(f"Unexpected error during minimal signup: {str(e)}")
            await self.session.rollback()
            raise DatabaseException(f"Failed to signup: {str(e)}")

    # ========================================================================
    # ACCOUNT SETUP - Updates account info and activates account
    # ========================================================================
    async def complete_account_setup(
        self,
        *,
        account_id: UUID,
        user_id: UUID,
        company_name: str,
        slug: str
    ) -> Dict[str, Any]:
        """
        Complete account setup - updates account info and seeds RBAC.
        Returns account, admin_info, user_roles, and user_permissions.
        """
        logger.info(f"Completing account setup for {account_id}")

        try:
            session = await self.get_session()
            account_repo = await self._get_account_repo()

            # Import services for cross-domain operations
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.user_role_service import UserRoleService

            # Get account
            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException("Account not found")

            # Update account info
            # Only generate new slug if it's different from current slug
            if account.slug == slug:
                final_slug = slug  # Keep existing slug if it matches
            else:
                final_slug = await account_repo.generate_unique_slug(slug)
            account = await account_repo.update_by_id(account_id, **{
                "name": company_name,
                "display_name": company_name,
                "slug": final_slug,
                "status": ACCOUNT_STATUS_ACTIVE
            })

            # Capture account details immediately after update to avoid lazy loading issues
            setup_account_id = account.id

            # Create/update Admin role with all permissions
            logger.info(f"Setting up Admin role for account {account_id}")

            session = await self.get_session()
            role_service = RoleService(session)
            user_role_service = UserRoleService(session)

            # Create or update Admin role with all permissions
            try:
                admin_role = await role_service.create_or_update_account_admin_role(
                    account_id=account_id,
                    created_by=user_id
                )
                logger.info(f"Admin role setup complete: {admin_role.id}")
            except Exception as role_error:
                logger.error(f"Failed to create admin role: {role_error}", exc_info=True)
                # Rollback and re-raise
                await self.session.rollback()
                raise

            # Create or update Account Viewer role with limited permissions
            try:
                viewer_role = await role_service.create_or_update_account_viewer_role(
                    account_id=account_id,
                    created_by=user_id
                )
                logger.info(f"Account Viewer role setup complete: {viewer_role.id}")
            except Exception as role_error:
                logger.error(f"Failed to create Account Viewer role: {role_error}", exc_info=True)
                # Rollback and re-raise
                await self.session.rollback()
                raise

            # Assign Admin role to the user
            admin_info = {}
            has_admin_role = False

            logger.info(f"👤 Assigning Admin role to user: {user_id}")
            try:
                logger.info(f"🔄 Calling user_role_service.assign_role()")
                logger.debug(f"  - user_id: {user_id}")
                logger.debug(f"  - role_id: {admin_role.id}")
                logger.debug(f"  - account_id: {account_id}")

                # Assign the Admin role to the user
                assign_result = await user_role_service.assign_role(
                    user_id=user_id,
                    role_id=admin_role.id,
                    account_id=account_id,
                    assigned_by=user_id  # Self-assigned during setup
                )

                if assign_result.success:
                    admin_info["admin_user_id"] = str(user_id)
                    admin_info["admin_assigned"] = True
                    admin_info["admin_role_id"] = str(admin_role.id)
                    has_admin_role = True
                    logger.info(f"✅ Successfully assigned Admin role to user {user_id}")
                    logger.info(f"  - User now has Admin role: {admin_role.name}")
                    logger.info(f"  - Role ID: {admin_role.id}")
                else:
                    logger.error(f"❌ Failed to assign Admin role to user {user_id}")
                    logger.error(f"  - Reason: {assign_result.message}")
                    logger.error(f"  - Error details: {assign_result.error if hasattr(assign_result, 'error') else 'N/A'}")

            except Exception as e:
                logger.error(f"❌ Exception while assigning Admin role to user {user_id}: {e}", exc_info=True)

            if not has_admin_role:
                logger.warning(f"⚠️ User {user_id} was not assigned Admin role - they will have limited permissions")


            # Commit the transaction
            await self.session.commit()
            logger.info(f"Account setup completed: {setup_account_id}")

            # Fetch user's roles and permissions AFTER role assignment
            # Use a new session to avoid transaction issues
            user_roles = []
            user_permissions = []
            logger.info(f"🎭 Fetching user roles and permissions for token generation")

            try:
                # Create new session for fetching roles and permissions
                new_session = await self.get_session()
                new_role_service = RoleService(new_session)
                new_user_role_service = UserRoleService(new_session)

                # Get user's roles after admin role assignment
                logger.info(f"📋 Getting user roles for user: {user_id}")
                user_role_result = await new_user_role_service.get_user_roles(user_id)

                if user_role_result.success and user_role_result.data:
                    roles_data = user_role_result.data.get('roles', [])
                    logger.info(f"✅ Found {len(roles_data)} roles for user")

                    # Extract role names
                    user_roles = [role_data['role_name'] for role_data in roles_data]
                    logger.info(f"  - Roles: {user_roles}")

                    # Get permissions for the admin role if assigned
                    if has_admin_role and admin_role:
                        try:
                            logger.info(f"🔐 Fetching permissions for Admin role: {admin_role.id}")
                            # Fetch the role with its permissions using get_role
                            admin_role_full = await new_role_service.get_role(admin_role.id)

                            if admin_role_full and hasattr(admin_role_full, 'role_permissions'):
                                # Extract permission keys from role_permissions relationship
                                user_permissions = [
                                    rp.permission.key
                                    for rp in (admin_role_full.role_permissions or [])
                                    if rp.permission and hasattr(rp.permission, 'key')
                                ]
                                logger.info(f"✅ User {user_id} has Admin role with {len(user_permissions)} permissions")
                                if user_permissions:
                                    logger.debug(f"  Sample permissions: {user_permissions[:5]}")
                                else:
                                    logger.warning(f"⚠️ Admin role has NO permissions!")
                            else:
                                logger.error(f"❌ Could not fetch permissions for Admin role {admin_role.id}")
                                logger.error(f"  - admin_role_full: {admin_role_full}")
                                logger.error(f"  - has role_permissions: {hasattr(admin_role_full, 'role_permissions') if admin_role_full else False}")
                        except Exception as perm_error:
                            logger.error(f"❌ Error fetching admin permissions: {perm_error}", exc_info=True)
                    else:
                        logger.warning(f"⚠️ User does not have admin role, skipping permission fetch")
                        logger.debug(f"  - has_admin_role: {has_admin_role}")
                        logger.debug(f"  - admin_role: {admin_role}")

                    logger.info(f"📊 Final token data:")
                    logger.info(f"  - User roles: {user_roles}")
                    logger.info(f"  - User permissions count: {len(user_permissions)}")
                else:
                    logger.error(f"❌ Failed to get user roles")
                    logger.error(f"  - Success: {user_role_result.success if user_role_result else 'N/A'}")
                    logger.error(f"  - Data: {user_role_result.data if user_role_result else 'N/A'}")
            except Exception as e:
                logger.error(f"❌ Exception while fetching user roles/permissions: {e}", exc_info=True)

            # Re-fetch account with a new session to avoid lazy loading and transaction issues
            new_account_repo = AccountRepository(await self.get_session())
            account_fresh = await new_account_repo.get_by_id(setup_account_id)

            return {
                "account": account_fresh,
                "admin_info": admin_info,
                "user_roles": user_roles,
                "user_permissions": user_permissions
            }

        except Exception as e:
            logger.error(f"Account setup failed: {e}", exc_info=True)
            await self.session.rollback()
            raise


    # ========================================================================
    # BASIC CRUD OPERATIONS
    # ========================================================================
    async def get_account(self, account_id: UUID) -> Optional[Account]:
        """Get account by ID."""
        logger.debug(f"Getting account: {account_id}")
        try:
            session = await self.get_session()
            account_repo = AccountRepository(session)
            account = await account_repo.get_by_id(account_id)
            if account:
                logger.debug(f"Account found: {account.name}")
            else:
                logger.warning(f"Account not found: {account_id}")
            return account
        except Exception as e:
            logger.error(f"Error retrieving account {account_id}: {e}", exc_info=True)
            return None

    async def list_accounts(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Account]:
        """List accounts with pagination and filtering."""
        logger.debug(f"Listing accounts (limit={limit}, offset={offset})")
        try:
            session = await self.get_session()
            account_repo = AccountRepository(session)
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
        update_data: Dict[str, Any]
    ) -> Optional[Account]:
        """Update account details."""
        logger.info(f"Updating account: {account_id}")
        try:
            session = await self.get_session()
            account_repo = AccountRepository(session)
            account = await account_repo.get_by_id(account_id)
            if not account:
                logger.warning(f"Account not found for update: {account_id}")
                return None

            # Handle nested settings and ui_labels merging
            if "settings" in update_data:
                current_settings = account.settings or {}
                current_settings.update(update_data["settings"])
                update_data["settings"] = current_settings

            if "ui_labels" in update_data:
                current_ui_labels = account.ui_labels or {}
                current_ui_labels.update(update_data["ui_labels"])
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

    # ========================================================================
    # COMPLETE SIGNUP - Combined signup and setup in one operation
    # ========================================================================
    async def create_account_complete(
        self,
        *,
        email: str,
        password: str,
        company_name: str,
        slug: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        country: Optional[str] = None,
        currency: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Complete signup and setup in one operation.
        Creates account, user, workspace, assigns roles, and activates account.

        Returns fully activated account with access token.
        """
        logger.info(f"=== STARTING COMPLETE SIGNUP for {email} ===")
        logger.info(f"Company: {company_name}, Slug: {slug}")

        try:
            # Step 1: Create minimal account first (status=SETUP_REQUIRED)
            minimal_result = await self.create_account_minimal(
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                country=country,
                currency=currency,
                timezone=timezone,
                language=language
            )

            # Step 2: Complete the setup using the created account
            account_id = minimal_result["account"].id
            user_id = minimal_result["user"].id

            setup_result = await self.complete_account_setup(
                account_id=account_id,
                user_id=user_id,
                company_name=company_name,
                slug=slug
            )

            # Return the setup result which includes the fully activated account
            return setup_result

        except Exception as e:
            logger.error(f"Complete signup failed for {email}: {e}", exc_info=True)
            await self.session.rollback()
            raise
