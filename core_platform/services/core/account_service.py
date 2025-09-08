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
from typing import Optional, Dict, Any, List
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core_platform.repositories import AccountRepository
from core_platform.services.token_service import TokenService
from core_platform.auth.core.token_helpers import create_refresh_token

from core_platform.entities.core.account import Account
from core_platform.constants import (
    ACCOUNT_STATUS_ACTIVE,
    MEMBERSHIP_STATUS_ACTIVE
)

from core_platform.exceptions.business import (
    DuplicateResourceException,
    ResourceNotFoundException,
    DatabaseException
)

from core_platform.utils.logging import get_logger
from core_platform.services.base_service import BaseService

logger = get_logger(__name__)


class AccountService(BaseService):
    """Streamlined Account Service using clean architecture principles."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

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
                        logger.warning(f"Failed to get role users: {result.error}")
                        return False
                        
                finally:
                    await fresh_session.close()
            
            # Should never reach here but return False as default
            return False
            
        except Exception as e:
            logger.error(f"Error checking for existing account admin: {e}", exc_info=True)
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
        is_admin: bool = True,
    ) -> Dict[str, Any]:
        """
        Minimal signup: create account (status=trial) and user.
        
        Args:
            is_admin: If True and no existing account admin, assign account-admin role.
                     If False or existing admin exists, assign member role instead.
                     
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
        logger.info(f"Signup parameters: is_admin={is_admin}, country={country}, timezone={timezone}")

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

        try:
            logger.info(f"Checking for existing account with base slug: {base_slug}")
            account_repo = AccountRepository(self.session)
            
            # Check if account already exists with this slug or similar
            existing_account = await account_repo.get_by_slug(base_slug)
            account = None
            similar_accounts = []
            
            if existing_account:
                logger.info(f"Account already exists with slug: {base_slug}")
                account = existing_account
            else:
                # Also check for numbered variations (e.g., company-1, company-2)
                import re
                slug_pattern = f"{base_slug}%"
                from sqlalchemy import select
                from core_platform.entities.core.account import Account
                stmt = select(Account).where(Account.slug.like(slug_pattern))
                result = await self.session.execute(stmt)
                similar_accounts = result.scalars().all()
                
                if similar_accounts:
                    # Use the first matching account (usually the primary one)
                    account = similar_accounts[0]
                    logger.info(f"Found similar account with slug: {account.slug}, using it instead of creating new")
                else:
                    logger.info(f"No existing account found, creating new account with base slug: {base_slug}")

            # Import services for cross-domain operations
            from core_platform.services.core.user_service import UserService
            from core_platform.services.core.membership_service import MembershipService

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

            # Use MembershipService for account membership
            logger.info(f"Adding user as account member with 'owner' role")
            membership_service = MembershipService(self.session)
            await membership_service.add_account_member(
                account_id=account.id,
                user_id=user.id,
                role="owner",
                permissions=None,
                auto_add_to_default_workspace=True
            )
            logger.info(f"✅ User added as account member")

            # Create and assign account-admin role
            logger.info(f"=== STARTING ROLE ASSIGNMENT PROCESS ===")
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.user_role_service import UserRoleService

            role_service = RoleService(self.session)
            user_role_service = UserRoleService(self.session)

            # Create account-admin role if it doesn't exist
            admin_role = None
            try:
                logger.info(f"Attempting to create account-admin role for account {account.id}")
                admin_role = await role_service.create_role(
                    name="Account Admin",
                    account_id=account.id,
                    description="Account-level administration"
                )
                logger.info(f"✅ Created account-admin role successfully: ID={admin_role.id}")
            except Exception as e:
                # Role might already exist, try to get it
                logger.info(f"Account-admin role creation failed ({e}), attempting to retrieve existing role")
                from core_platform.repositories.core.role import RoleRepository
                role_repo = RoleRepository(self.session)
                admin_role = await role_repo.get_by_slug("account_admin", account.id)
                if admin_role:
                    logger.info(f"✅ Found existing account-admin role: ID={admin_role.id}")
                else:
                    logger.error(f"❌ CRITICAL: Could not create or find account-admin role for account {account.id}")

            # Assign workspace.create permission to the role
            if admin_role:
                from core_platform.services.core.permission_service import PermissionService
                permission_service = PermissionService(self.session)

                # Create workspace permissions
                workspace_permissions = [
                    {"key": "workspace.create", "description": "Create new workspaces"},
                    {"key": "workspace.read", "description": "View workspace details"},
                    {"key": "workspace.update", "description": "Update workspace information"},
                    {"key": "workspace.delete", "description": "Delete workspaces"},
                ]

                for perm_data in workspace_permissions:
                    try:
                        permission = await permission_service.create_permission(
                            account_id=account.id,
                            key=perm_data["key"],
                            description=perm_data["description"]
                        )
                        await role_service.assign_permission(admin_role.id, permission.id)
                        logger.debug(f"Assigned permission {perm_data['key']} to account-admin role")
                    except Exception as e:
                        logger.debug(f"Could not assign permission {perm_data['key']}: {e}")

            # Determine which role to assign based on is_admin and existing admins
            # NOTE: This MUST be outside the if admin_role block to ensure role assignment always happens
            logger.info(f"=== DETERMINING ROLE TO ASSIGN (is_admin={is_admin}) ===")
            role_to_assign = None
            role_name = None
            
            if is_admin and account:  # Only check if we have an account to check
                logger.info(f"Checking if account {account.id} already has an account admin...")
                # Check if there's already an account admin for this account
                # IMPORTANT: This check must use a fresh session to see committed data
                try:
                    has_existing_admin = await self._has_existing_account_admin(account.id)
                    logger.info(f"Admin check result for account {account.id}: has_existing_admin={has_existing_admin}")
                except Exception as e:
                    logger.error(f"Failed to check for existing admin: {e}", exc_info=True)
                    has_existing_admin = False
                
                if has_existing_admin:
                    logger.info(f"⚠️ Account {account.id} already has account admin(s). Will assign viewer role instead.")
                    role_to_assign = None  # Will create viewer role below
                    role_name = "viewer"
                else:
                    logger.info(f"✅ No existing account admin found. Will assign account-admin role.")
                    role_to_assign = admin_role
                    role_name = "account-admin"
                    if not admin_role:
                        logger.error(f"❌ CRITICAL: Cannot assign account-admin role because it doesn't exist!")
            else:
                logger.info(f"is_admin=False. Will assign viewer role.")
                role_to_assign = None  # Will create viewer role below
                role_name = "viewer"
            
            # If not assigning admin role, create and assign viewer role
            if role_to_assign is None:
                try:
                    viewer_role = await role_service.create_role(
                        name="Viewer",
                        account_id=account.id,
                        description="Read-only access"
                    )
                    role_to_assign = viewer_role
                    logger.info(f"Created viewer role for account {account.id}")
                except Exception:
                    # Role might already exist, try to get it
                    from core_platform.repositories.core.role import RoleRepository
                    role_repo = RoleRepository(self.session)
                    viewer_role = await role_repo.get_by_slug("viewer", account.id)
                    role_to_assign = viewer_role
                    logger.debug(f"Viewer role already exists for account {account.id}")
            
            # Assign the determined role to the user
            logger.info(f"=== ASSIGNING ROLE TO USER ===")
            if role_to_assign:
                try:
                    logger.info(f"Assigning {role_name} role (ID={role_to_assign.id}) to user {user.id}")
                    await user_role_service.assign_role(
                        user_id=user.id,
                        role_id=role_to_assign.id,
                        account_id=account.id
                    )
                    logger.info(f"✅ SUCCESS: Assigned {role_name} role to user {user.id}")
                except Exception as e:
                    logger.error(f"❌ FAILED to assign {role_name} role: {e}", exc_info=True)
            else:
                logger.error(f"❌ CRITICAL: Could not determine role to assign for user {user.id}")

            await self.session.commit()
            logger.info(f"✅ Database transaction committed successfully")

            # Get user's roles and permissions for the token
            user_roles = []
            user_permissions = []
            
            if role_to_assign:
                # Get the role's slug/name for the token
                user_roles.append(role_to_assign.slug if hasattr(role_to_assign, 'slug') else role_name)
                
                # Set permissions based on role
                if role_name == "account-admin":
                    user_permissions = ["*"]  # Admin gets all permissions
                elif role_name == "viewer":
                    user_permissions = ["read", "list"]  # Viewer gets read-only permissions
                else:
                    user_permissions = []  # Default no permissions
                    
            logger.info(f"User roles for token: {user_roles}")
            logger.info(f"User permissions for token: {user_permissions[:5]}...")  # Log first 5 for brevity

            token_service = TokenService()
            access_token = token_service.create_token(
                user_id=str(user.id),
                claims={
                    "email": user.email,
                    "account_id": str(account.id),
                    "account_slug": account.slug,
                    "account_status": account.status,
                    "roles": user_roles,
                    "permissions": user_permissions,
                },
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
            logger.info(f"Role assigned: {role_name}")
            
            return {
                "account": account,
                "user": user,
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
        slug: str,
        is_admin: bool = True,
        admin_invite_email: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Complete account setup - updates account info and seeds RBAC.
        """
        logger.info(f"Completing account setup for {account_id}")

        try:
            account_repo = AccountRepository(self.session)

            # Import services for cross-domain operations
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.permission_service import PermissionService
            from core_platform.services.core.user_role_service import UserRoleService

            # Get account
            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException("Account not found")

            # Update account info
            final_slug = await account_repo.generate_unique_slug(slug)
            account = await account_repo.update_by_id(account_id, **{
                "name": company_name,
                "display_name": company_name,
                "slug": final_slug,
                "status": ACCOUNT_STATUS_ACTIVE
            })

            # Seed RBAC using services
            logger.info(f"Seeding RBAC for account {account_id}")

            permission_service = PermissionService(self.session)
            role_service = RoleService(self.session)
            user_role_service = UserRoleService(self.session)

            # Define core permissions
            permissions_data = [
                {"key": "account.view", "description": "View account details"},
                {"key": "account.update", "description": "Update account information"},
                {"key": "account.delete", "description": "Delete account"},
                {"key": "account.admin", "description": "Full account administration"},
                {"key": "workspace.create", "description": "Create new workspaces"},
                {"key": "workspace.view", "description": "View workspace details"},
                {"key": "workspace.update", "description": "Update workspace information"},
                {"key": "workspace.delete", "description": "Delete workspaces"},
                {"key": "workspace.admin", "description": "Full workspace administration"},
                {"key": "user.create", "description": "Create new users"},
                {"key": "user.view", "description": "View user details"},
                {"key": "user.update", "description": "Update user information"},
                {"key": "user.delete", "description": "Delete users"},
                {"key": "user.admin", "description": "Full user administration"},
                {"key": "role.create", "description": "Create new roles"},
                {"key": "role.view", "description": "View role details"},
                {"key": "role.update", "description": "Update role information"},
                {"key": "role.delete", "description": "Delete roles"},
                {"key": "role.assign", "description": "Assign roles to users"},
                {"key": "role.admin", "description": "Full role administration"},
            ]

            # Create permissions using PermissionService
            created_permissions = []
            for perm_data in permissions_data:
                try:
                    permission = await permission_service.create_permission(
                        account_id=account_id,
                        key=perm_data["key"],
                        description=perm_data["description"]
                    )
                    created_permissions.append(permission)
                    logger.debug(f"Created permission: {perm_data['key']}")
                except Exception:
                    # Permission already exists, continue
                    logger.debug(f"Permission already exists: {perm_data['key']}")
                    continue

            # Create Admin role using RoleService
            admin_role = None
            try:
                admin_role = await role_service.create_role(
                    name="Admin",
                    account_id=account_id,
                    description="Full administrative access to the account"
                )

                # Assign all permissions to Admin role
                for permission in created_permissions:
                    await role_service.assign_permission(admin_role.id, permission.id)

                logger.info(f"Created Admin role with {len(created_permissions)} permissions")
            except Exception:
                logger.debug("Admin role already exists")

            # Create Member role using RoleService
            try:
                member_role = await role_service.create_role(
                    name="Member",
                    account_id=account_id,
                    description="Basic member access"
                )
                logger.info(f"Created Member role for account {account_id}")
            except Exception:
                logger.debug("Member role already exists")

            # Handle admin assignment
            admin_info = {}
            if is_admin and admin_role:
                try:
                    await user_role_service.assign_role(
                        user_id=user_id,
                        role_id=admin_role.id,
                        account_id=account_id
                    )
                    admin_info["admin_user_id"] = str(user_id)
                    admin_info["admin_assigned"] = True
                    admin_info["admin_role_id"] = str(admin_role.id)
                    logger.info(f"Assigned Admin role to user {user_id}")
                except Exception:
                    logger.debug(f"User {user_id} already has Admin role")
                    admin_info["admin_user_id"] = str(user_id)
                    admin_info["admin_assigned"] = True
            elif admin_invite_email:
                admin_info["admin_invite_email"] = admin_invite_email
                admin_info["admin_invitation_sent"] = False
                admin_info["message"] = "Admin invitation feature pending implementation"

            rbac_summary = {
                "permissions_created": len(created_permissions),
                "roles_created": 2 if admin_role else 0,
                "admin_role_assigned": is_admin
            }

            await self.session.commit()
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
            await self.session.rollback()
            raise

    # ========================================================================
    # DOMAIN ENABLING - Enable finance domain with RBAC seeding
    # ========================================================================
    async def enable_finance_domain(
        self,
        *,
        account_id: UUID,
        capex_admin_emails: Optional[List[str]] = None,
        proposal_initiator_emails: Optional[List[str]] = None,
        approver_emails: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Enable finance domain: seed roles/permissions and assign users."""

        try:
            account_repo = AccountRepository(self.session)

            # Import services for cross-domain operations
            from core_platform.services.core.permission_service import PermissionService
            from core_platform.services.core.role_service import RoleService
            from core_platform.services.core.user_service import UserService
            from core_platform.services.core.user_role_service import UserRoleService

            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException("Account not found")

            progress: List[Dict[str, Any]] = []

            # Enable finance domain flag
            settings = account.settings or {}
            domains = settings.get("domains", {})
            domains["finance"] = True
            settings["domains"] = domains
            await account_repo.update_by_id(account_id, settings=settings)
            progress.append({"step": "domain_flag_set", "status": "done", "domain": "finance"})

            # Seed finance permissions using PermissionService
            permission_service = PermissionService(self.session)
            finance_perms = [
                {"key": "capex.admin", "description": "Full CAPEX administration"},
                {"key": "capex.read", "description": "Read CAPEX data"},
                {"key": "capex.project.create", "description": "Create CAPEX projects"},
                {"key": "capex.project.read", "description": "Read CAPEX projects"},
                {"key": "capex.project.update", "description": "Update CAPEX projects"},
                {"key": "proposal.create", "description": "Create proposals"},
                {"key": "proposal.read", "description": "Read proposals"},
                {"key": "proposal.update_own", "description": "Update own proposals"},
                {"key": "proposal.submit", "description": "Submit proposals"},
                {"key": "proposal.read_assigned", "description": "Read assigned proposals"},
                {"key": "proposal.approve", "description": "Approve proposals"},
                {"key": "proposal.reject", "description": "Reject proposals"},
            ]

            for perm_data in finance_perms:
                try:
                    await permission_service.create_permission(
                        account_id=account_id,
                        key=perm_data["key"],
                        description=perm_data["description"]
                    )
                except Exception:
                    # Permission already exists
                    continue

            progress.append({"step": "finance_permissions_seeded", "status": "done", "count": len(finance_perms)})

            # Create finance roles using RoleService
            role_service = RoleService(self.session)

            async def _ensure_role(slug: str, name: str, perm_keys: List[str]) -> UUID:
                try:
                    role = await role_service.create_role(
                        name=name,
                        account_id=account_id,
                        description=f"{name} role"
                    )
                    # Assign permissions to role
                    # Get permissions individually since get_permissions_by_keys might not exist
                    from core_platform.repositories.core.permission import PermissionRepository
                    perm_repo = PermissionRepository(self.session)
                    permissions = []
                    for key in perm_keys:
                        perm = await perm_repo.get_by_key(account_id, key)
                        if perm:
                            permissions.append(perm)
                    for permission in permissions:
                        await role_service.assign_permission(role.id, permission.id)
                    return role.id
                except Exception:
                    # Role already exists, get it
                    from core_platform.repositories.core.role import RoleRepository
                    role_repo = RoleRepository(self.session)
                    role = await role_repo.get_by_slug(account_id, slug)
                    return role.id if role else None

            capex_admin_role = await _ensure_role(
                "capex_admin", "Capex Admin",
                ["capex.admin", "capex.read", "capex.project.create", "capex.project.read",
                 "capex.project.update", "proposal.create", "proposal.read", "proposal.submit",
                 "proposal.update_own"]
            )
            proposal_initiator_role = await _ensure_role(
                "proposal_initiator", "Proposal Initiator",
                ["proposal.create", "proposal.read", "proposal.update_own", "proposal.submit"]
            )
            approver_role = await _ensure_role(
                "approver", "Approver",
                ["proposal.read_assigned", "proposal.approve", "proposal.reject"]
            )

            roles_seeded = ["capex_admin", "proposal_initiator", "approver"]
            progress.append({"step": "finance_roles_seeded", "status": "done", "roles": roles_seeded})

            # Assign users to roles using UserService and UserRoleService
            user_service = UserService(self.session)
            user_role_service = UserRoleService(self.session)

            async def _assign_emails(emails: Optional[List[str]], role_id: UUID):
                if not emails or not role_id:
                    return
                for email in emails:
                    e = (email or "").strip().lower()
                    if not e:
                        continue
                    try:
                        from core_platform.repositories.core.user import UserRepository
                        user_repo = UserRepository(self.session)
                        user = await user_repo.get_by_email(e)
                        if not user:
                            # create_user returns tuple (user, temp_password)
                            user, _ = await user_service.create_user(
                                email=e,
                                first_name=e.split("@")[0],
                                last_name="",
                                account_id=account_id
                            )
                        await user_role_service.assign_role(
                            user_id=user.id,
                            role_id=role_id,
                            account_id=account_id
                        )
                    except Exception as ex:
                        logger.warning(f"Failed to assign role to {e}: {ex}")
                        continue

            assigned_counts = {"capex_admin": 0, "proposal_initiator": 0, "approver": 0}

            if capex_admin_emails and capex_admin_role:
                await _assign_emails(capex_admin_emails, capex_admin_role)
                assigned_counts["capex_admin"] = len([e for e in capex_admin_emails if (e or "").strip()])
            if proposal_initiator_emails and proposal_initiator_role:
                await _assign_emails(proposal_initiator_emails, proposal_initiator_role)
                assigned_counts["proposal_initiator"] = len([e for e in proposal_initiator_emails if (e or "").strip()])
            if approver_emails and approver_role:
                await _assign_emails(approver_emails, approver_role)
                assigned_counts["approver"] = len([e for e in approver_emails if (e or "").strip()])

            progress.append({"step": "finance_assignments", "status": "done", "assigned": assigned_counts})

            await self.session.commit()
            return {"domain": "finance", "enabled": True, "roles_seeded": roles_seeded, "progress": progress}

        except Exception as e:
            logger.error(f"Finance domain enablement failed: {e}", exc_info=True)
            await self.session.rollback()
            raise

    # ========================================================================
    # BASIC CRUD OPERATIONS
    # ========================================================================
    async def get_account(self, account_id: UUID) -> Optional[Account]:
        """Get account by ID."""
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
        update_data: Dict[str, Any]
    ) -> Optional[Account]:
        """Update account details."""
        logger.info(f"Updating account: {account_id}")
        try:
            account_repo = AccountRepository(self.session)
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
