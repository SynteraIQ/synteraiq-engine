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
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.utils.token_utils import create_refresh_token
from core_platform.constants import ACCOUNT_STATUS_ACTIVE
from core_platform.entities.core.account import Account
from core_platform.exceptions.business import (
    DatabaseException,
    DuplicateResourceException,
    ResourceNotFoundException,
)

from core_platform.repositories import AccountRepository, UserRepository, AccountMembershipRepository
from core_platform.repositories.core.user_role import UserRoleRepository
from core_platform.entities.core.memberships import AccountMembership
from core_platform.services.base_service import BaseService
from core_platform.services.core.user_service import UserService
from core_platform.services.error_codes import ErrorCode, get_error_metadata
from core_platform.services.token_service import TokenService
from core_platform.services.audit.event_store_service import EventStoreService
from core_platform.db.async_session import get_async_session
from core_platform.services.core.role_service import RoleService
from core_platform.services.core.user_role_service import UserRoleService



from core_platform.utils.logging import get_logger
import secrets
import re



logger = get_logger(__name__)


class AccountService(BaseService):
    """Streamlined Account Service using clean architecture principles."""

    def __init__(
        self,
        session: Optional[AsyncSession] = None,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None,
        account_repo: Optional['AccountRepository'] = None
    ):
        """Initialize AccountService with optional repository dependencies.

        Args:
            session: Database session
            current_user_id: Current user ID for audit
            request_id: Request ID for tracing
            session_id: Session ID for tracking
            account_repo: Injected AccountRepository (optional)
        """
        super().__init__(session, current_user_id, request_id, session_id)
        self._account_repo = account_repo


    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "AccountService"

    async def _get_account_repo(self) -> 'AccountRepository':
        """Get or create AccountRepository."""
        if not self._account_repo:
            session = await self.get_session()
            self._account_repo = AccountRepository(session)
        return self._account_repo



    # ========================================================================
    # PUBLIC SIGNUP - Creates account and admin user (minimal setup)
    # ========================================================================
    async def create_account_minimal(
        self,
        *,
        email: str,
        password: Optional[str] = None,  # Optional for SSO users
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        country: Optional[str] = None,
        currency: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
        user_settings: Optional[Dict[str, Any]] = None,  # For SSO/external auth metadata
        is_sso: bool = False,  # True if called from SSO flow (allows existing users)
    ) -> Dict[str, Any]:
        """
        Minimal signup: create account (status=trial) and user.

        Works for both regular signup (with password) and SSO signup (without password).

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
            base = re.sub(r"[^a-z0-9-]", "-", value.lower()).strip("-")
            return base or "account"

        if is_corporate:
            base_slug = _sanitize_slug(domain.split(".")[0])
            account_type = "business"
            account_name = base_slug.capitalize()
        else:
            base_slug = f"personal-{secrets.token_hex(3)}"
            account_type = "individual"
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

                # Emit audit event for account creation
                try:
                    event_service = EventStoreService(session)
                    await event_service.store_event(
                        event_type="account.created",
                        entity_type="account",
                        entity_id=account.id,
                        account_id=account.id,
                        payload={
                            "account_id": str(account.id),
                            "name": account.name,
                            "slug": account.slug,
                            "type": account.type,
                            "status": account.status,
                            "subscription_tier": account.subscription_tier,
                            "primary_email": account.primary_email,
                            "country": account.country,
                            "currency": account.currency
                        },
                        actor_id=None,  # System-created during signup
                        metadata={"email": email, "is_sso": is_sso}
                    )
                except Exception as e:
                    logger.warning(f"Failed to emit audit event for account creation: {e}")

            # Check if user already exists (common for SSO)
            logger.info(f"Checking if user exists: {email}")
            user_service = UserService(self.session)
            user_repo = UserRepository(self.session)

            existing_user = await user_repo.get_by_email(email.lower())

            if existing_user:
                # User exists - check membership and roles before deciding
                logger.info(f"User {email} already exists, checking membership and roles")
                user = existing_user
                temp_password = None

                # Check if membership exists
                membership_repo = AccountMembershipRepository(self.session)
                existing_membership = await membership_repo.get(account.id, user.id)

                # Check if user has any roles in this account
                user_role_repo = UserRoleRepository(self.session)
                user_roles = await user_role_repo.get_user_roles(
                    user_id=user.id,
                    account_id=account.id
                )
                has_roles = len(user_roles) > 0

                if existing_membership and has_roles:
                    # User is fully set up - should sign in instead
                    if not is_sso:
                        logger.warning(f"User {email} already exists with membership and roles - directing to sign in")
                        raise DuplicateResourceException(
                            f"An account with email {email} already exists. Please sign in instead."
                        )
                    else:
                        logger.info(f"SSO: User {email} already fully configured")
                else:
                    # User exists but missing membership or roles - fix it (idempotent)
                    logger.info(f"User {email} exists but missing setup, completing configuration")

                    if not existing_membership:
                        # Create membership
                        logger.info(f"Creating account membership for user {email}")
                        await membership_repo.upsert(
                            account_id=account.id,
                            user_id=user.id,
                            status="active",
                            role_hint="user"
                        )
                        logger.info(f"✅ Membership created")

                    # Role will be assigned in complete_account_setup if first user
                    logger.info(f"User {email} membership ensured, will check roles in setup")
            else:
                # User doesn't exist - create new user
                logger.info(f"Creating new user for email: {email}")

                # Extract name from email if not provided
                fn = first_name or email.split("@")[0]
                ln = last_name or "User"  # Default last name if not provided

                # create_user returns a tuple of (user, temp_password)
                user, temp_password = await user_service.create_user(
                    self.session,
                    email=email.lower(),
                    first_name=fn,
                    last_name=ln,
                    password=password,
                    account_id=account.id,
                    workspace_ids=None,
                    role_slug=None,
                    settings=user_settings  # Pass SSO/external settings
                )
                logger.info(f"✅ User created successfully: ID={user.id}, email={user.email}")

            # Business units will be created later by users when needed
            # No default workspace creation during signup
            logger.info(f"Account created ({account.type}), users can create business units as needed")


            logger.info(f"✅ Database transaction committed successfully")

            # For minimal signup, no roles/permissions are assigned yet
            # Roles will be assigned later during account setup
            user_roles = []
            user_permissions = []

            token_service = TokenService()

            # Build minimal account-level token claims
            token_claims = {
                "email": user.email,
                "account_id": str(account.id),
                "account_slug": account.slug,
                "account_status": account.status
            }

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
                "workspace": None,  # No default workspace - users create business units as needed
                "access_token": access_token,
                "refresh_token": refresh_token,
                "roles": user_roles,
                "permissions": user_permissions,
            }

        except IntegrityError as e:
            logger.error(f"Integrity error during minimal signup: {str(e)}")
            # FastAPI handles rollback automatically on exceptions
            if "email" in str(e).lower():
                raise DuplicateResourceException(f"Email '{email}' is already registered")
            elif "slug" in str(e).lower():
                raise DuplicateResourceException(f"Account slug '{base_slug}' already exists")
            else:
                raise DatabaseException(f"Database constraint violation: {str(e.orig)}")
        except Exception as e:
            logger.error(f"Unexpected error during minimal signup: {str(e)}")
            # FastAPI handles rollback automatically on exceptions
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
        Complete account setup - updates account info, activates account, and bootstraps admin.
        Returns account, admin_info, user_roles, and user_permissions.

        Creates Account Admin role with ALL permissions and assigns it to the first user.
        This solves the permission bootstrap problem - first user can create other roles.
        """
        logger.info(f"Completing account setup for {account_id}")

        try:
            session = await self.get_session()
            account_repo = await self._get_account_repo()

            # Import services for cross-domain operations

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

            # Emit audit event for account activation
            try:
                event_service = EventStoreService(session)
                await event_service.store_event(
                    event_type="account.activated",
                    entity_type="account",
                    entity_id=account_id,
                    account_id=account_id,
                    payload={
                        "account_id": str(account_id),
                        "name": company_name,
                        "slug": final_slug,
                        "previous_status": "trial",
                        "new_status": ACCOUNT_STATUS_ACTIVE
                    },
                    actor_id=user_id,
                    metadata={"setup_completed_by": str(user_id)}
                )
            except Exception as e:
                logger.warning(f"Failed to emit audit event for account activation: {e}")

            # Capture account details immediately after update to avoid lazy loading issues
            setup_account_id = account.id

            # Bootstrap: Check if this is the first user in the account
            # First user gets Account Admin role, others get no role (must be assigned manually)
            session = await self.get_session()

            # Check if THIS user already has roles in the account
            user_role_repo = UserRoleRepository(session)
            existing_user_roles = await user_role_repo.get_user_roles(
                user_id=user_id,
                account_id=account_id
            )

            logger.info(f"[ACCOUNT_SETUP] User {user_id} has {len(existing_user_roles)} existing roles")

            admin_info = {}
            has_admin_role = False

            # If user has no roles yet, check if they should be admin
            if len(existing_user_roles) == 0:
                # Check total user count using repository (clean architecture)
                account_membership_repo = AccountMembershipRepository(session)
                user_count = await account_membership_repo.count(account_id=account_id)

                logger.info(f"[ACCOUNT_SETUP] Account has {user_count} total users")

                if user_count == 1:
                    # First user - assign Account Admin role
                    logger.info(f"[ACCOUNT_SETUP] First user - creating and assigning Account Admin role")

                    role_service = RoleService(session)
                    user_role_service = UserRoleService(session)

                    # Seed ChatGPT-style roles: Owner, Admin, Member
                    try:
                        seeded_roles = await role_service.seed_chatgpt_style_roles(
                            account_id=account_id,
                            created_by=user_id
                        )
                        logger.info(f"✅ Seeded ChatGPT-style roles: {list(seeded_roles.keys())}")
                    except Exception as role_error:
                        logger.error(f"Failed to seed ChatGPT-style roles: {role_error}", exc_info=True)
                        # FastAPI handles rollback automatically on exceptions
                        raise

                    # Assign Owner role to the first user (full access)
                    owner_role = seeded_roles["Owner"]
                    try:
                        assign_result = await user_role_service.assign_role(
                            user_id=user_id,
                            role_id=owner_role.id,
                            account_id=account_id,
                            assigned_by=user_id  # Self-assigned during bootstrap
                        )

                        if assign_result.success:
                            admin_info["admin_user_id"] = str(user_id)
                            admin_info["admin_assigned"] = True
                            admin_info["admin_role_id"] = str(owner_role.id)
                            has_admin_role = True
                            logger.info(f"✅ First user {user_id} assigned Owner role (full access)")
                        else:
                            logger.error(f"❌ Failed to assign Owner role: {assign_result.message}")

                    except Exception as e:
                        logger.error(f"❌ Exception assigning Owner role: {e}", exc_info=True)
                else:
                    # Not the first user - no automatic role assignment
                    logger.info(f"[ACCOUNT_SETUP] User {user_id} is not the first user - no automatic admin role")
                    admin_info = {
                        "admin_user_id": None,
                        "admin_assigned": False,
                        "message": "Not first user - role must be assigned manually"
                    }
            else:
                # User already has roles - skip role assignment
                logger.info(f"[ACCOUNT_SETUP] User {user_id} already has {len(existing_user_roles)} roles - skipping assignment")
                admin_info = {
                    "admin_user_id": None,
                    "admin_assigned": False,
                    "message": "User already has roles"
                }
                has_admin_role = any(role.slug == "account-admin" for role in existing_user_roles)


            # Ensure default workspace exists (ChatGPT-style: one workspace per account)
            from core_platform.repositories.core.workspace import WorkspaceRepository
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
            from core_platform.entities.core.workspace import Workspace

            workspace_repo = WorkspaceRepository(session)
            workspace_membership_repo = WorkspaceMembershipRepository(session)

            # Check if workspace exists for this account
            existing_workspaces = await workspace_repo.find_many(
                filters={'account_id': account_id},
                limit=1
            )

            default_workspace = existing_workspaces[0] if existing_workspaces else None

            if not default_workspace:
                # Create default workspace
                logger.info(f"Creating default workspace for account {account_id}")
                default_workspace = await workspace_repo.create(
                    account_id=account_id,
                    name="Default Workspace",
                    slug="default",
                    description="Default workspace",
                    is_default=True,
                    type="department",
                    created_by=user_id
                )
                logger.info(f"✅ Created default workspace {default_workspace.id}")
            else:
                logger.info(f"Default workspace already exists: {default_workspace.id}")

            # Ensure user is added to the default workspace
            existing_membership = await workspace_membership_repo.get(
                workspace_id=default_workspace.id,
                user_id=user_id
            )

            if not existing_membership:
                await workspace_membership_repo.add_user_to_workspace(
                    workspace_id=default_workspace.id,
                    user_id=user_id,
                    role="member",
                    created_by=user_id
                )
                logger.info(f"✅ Added user {user_id} to default workspace {default_workspace.id}")

            # Commit the transaction
            logger.info(f"Account setup completed: {setup_account_id}")

            # Fetch user's roles and permissions after admin role assignment
            user_roles = []
            user_permissions = []

            if has_admin_role:
                # User has admin role - they get all permissions via wildcard
                user_roles = ["Account Admin"]
                user_permissions = ["*"]  # All permissions
                logger.info(f"✅ Bootstrap user has admin role with all permissions")
            else:
                logger.warning(f"⚠️ Bootstrap user was not assigned admin role")

            if not admin_info:
                admin_info = {
                    "admin_user_id": str(user_id),
                    "admin_assigned": has_admin_role,
                    "message": "Bootstrap admin role assignment"
                }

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
            # FastAPI handles rollback automatically on exceptions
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

                # Emit audit event for account update
                try:
                    event_service = EventStoreService(session)
                    await event_service.store_event(
                        event_type="account.updated",
                        entity_type="account",
                        entity_id=account_id,
                        account_id=account_id,
                        payload={
                            "account_id": str(account_id),
                            "updated_fields": list(update_data.keys()),
                            "changes": update_data
                        },
                        actor_id=None,  # TODO: Pass updated_by parameter
                        metadata=None
                    )
                except Exception as e:
                    logger.warning(f"Failed to emit audit event for account update: {e}")

                logger.info(f"Account updated successfully: {account_id}")
                return updated_account
            return account
        except Exception as e:
            logger.error(f"Error updating account {account_id}: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            return None

    # ========================================================================
    # COMPLETE SIGNUP - Combined signup and setup in one operation
    # ========================================================================
    async def create_account_complete(
        self,
        *,
        email: str,
        password: Optional[str] = None,  # Optional for SSO users
        company_name: str,
        slug: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        country: Optional[str] = None,
        currency: Optional[str] = None,
        timezone: Optional[str] = None,
        language: Optional[str] = None,
        user_settings: Optional[Dict[str, Any]] = None,  # For SSO/external auth metadata
        is_sso: bool = False,  # True if called from SSO flow
        auto_seed_playbooks: bool = False,  # True to auto-seed playbooks (OAuth signups)
    ) -> Dict[str, Any]:
        """
        Complete signup and setup in one operation.
        Creates account, user, assigns roles, and activates account.

        Works for both regular signup (with password) and SSO signup (without password).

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
                language=language,
                user_settings=user_settings,  # Pass through to user creation
                is_sso=is_sso  # Pass through SSO flag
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

            # Step 3: Auto-seed playbooks if requested (for OAuth signups)
            if auto_seed_playbooks:
                await self._seed_playbooks_for_account(account_id, user_id)

            # Return the setup result which includes the fully activated account
            return setup_result

        except Exception as e:
            logger.error(f"Complete signup failed for {email}: {e}", exc_info=True)
            # FastAPI handles rollback automatically on exceptions
            raise

    async def ensure_playbooks_seeded(
        self,
        account_id: UUID,
        user_id: UUID
    ) -> None:
        """
        Ensure native playbooks are seeded for an account (idempotent).
        Safe to call on every OAuth authentication (signup and signin).

        Errors are logged but do not fail the calling operation.

        Args:
            account_id: Account ID
            user_id: User ID (for audit trail)
        """
        await self._seed_playbooks_for_account(account_id, user_id)

    async def _seed_playbooks_for_account(
        self,
        account_id: UUID,
        user_id: UUID
    ) -> None:
        """
        Seed native playbooks for an account.
        Called automatically for OAuth signups and signins.

        Errors are logged but do not fail account creation/authentication.

        Args:
            account_id: Account ID
            user_id: User ID (for audit trail)
        """
        try:
            from core_platform.services.playbook_service import PlaybookService

            playbook_service = PlaybookService(self.session)
            result = await playbook_service.seed_native_playbooks(
                account_id=account_id,
                user_id=user_id
            )

            if result.success:
                logger.info(f"Auto-seeded playbooks for account {account_id}")
            else:
                logger.warning(f"Playbook seeding returned non-success for account {account_id}: {result.message}")

        except Exception as e:
            # Log error but don't fail account creation/authentication
            logger.error(
                f"Failed to auto-seed playbooks for account {account_id}: {e}",
                exc_info=True
            )
            # Operation continues successfully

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

            async for fresh_session in get_async_session():
                try:
                    # Get the account-admin role for this account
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
