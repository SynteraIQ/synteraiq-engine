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
    ACCOUNT_STATUS_ACTIVE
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

            # Get or create default workspace for the account
            from core_platform.services.core.workspace_service import WorkspaceService
            from core_platform.repositories.core.workspace import WorkspaceRepository
            from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository

            workspace_service = WorkspaceService(self.session)
            workspace_repo = WorkspaceRepository(self.session)
            membership_repo = WorkspaceMembershipRepository(self.session)

            workspace_slug = "default"

            # Check if default workspace already exists for this account (using repository)
            default_workspace = await workspace_repo.get_by_slug(workspace_slug, account.id)

            if default_workspace:
                logger.info(f"Default workspace already exists for account {account.slug}: ID={default_workspace.id}")
            else:
                logger.info(f"Creating default workspace for account {account.slug}")
                default_workspace = await workspace_service.create_workspace(
                    account_id=account.id,
                    name="Main Workspace",
                    slug=workspace_slug,
                    description="Primary workspace for your organization",
                    is_default=True,
                    settings={
                        "features": {
                            "capex": True,
                            "budget": True,
                            "workflow": True
                        },
                        "iq_modules": {
                            "InsightsIQ": True,
                            "AssistIQ": True,
                            "PredictIQ": False,
                            "AutomateIQ": False
                        }
                    }
                )
                logger.info(f"✅ Default workspace created: ID={default_workspace.id}, slug={default_workspace.slug}")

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
                logger.info(f"✅ User added to default workspace with role: {user_role} (existing members before: {existing_members_count})")
            else:
                logger.info(f"User already a member of default workspace")


            await self.session.commit()
            logger.info(f"✅ Database transaction committed successfully")

            # For minimal signup, we don't assign any roles yet
            # Roles will be assigned later through proper role management
            user_roles = []
            user_permissions = []
                    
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
                    "workspace_id": str(default_workspace.id),  # Include default workspace
                    "workspace_slug": default_workspace.slug,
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
            setup_account_slug = account.slug
            setup_account_status = account.status

            # Seed RBAC using services
            logger.info(f"Seeding RBAC for account {account_id}")

            permission_service = PermissionService(self.session)
            role_service = RoleService(self.session)
            user_role_service = UserRoleService(self.session)

            # Define core permissions (standardized to use .read instead of .view)
            permissions_data = [
                # Account permissions
                {"key": "account.read", "description": "View account details"},
                {"key": "account.update", "description": "Update account information"},
                {"key": "account.delete", "description": "Delete account"},
                {"key": "account.admin", "description": "Full account administration"},
                
                # Workspace permissions
                {"key": "workspace.create", "description": "Create new workspaces"},
                {"key": "workspace.read", "description": "View workspace details"},
                {"key": "workspace.update", "description": "Update workspace information"},
                {"key": "workspace.delete", "description": "Delete workspaces"},
                {"key": "workspace.admin", "description": "Full workspace administration"},
                
                # Workspace nested permissions
                {"key": "workspace.members.create", "description": "Add workspace members"},
                {"key": "workspace.members.read", "description": "View workspace members"},
                {"key": "workspace.members.update", "description": "Update workspace member roles"},
                {"key": "workspace.members.delete", "description": "Remove workspace members"},
                {"key": "workspace.settings.read", "description": "View workspace settings"},
                {"key": "workspace.settings.update", "description": "Update workspace settings"},
                {"key": "workspace.activity.read", "description": "View workspace activity logs"},
                
                # User permissions
                {"key": "user.create", "description": "Create new users"},
                {"key": "user.read", "description": "View user details"},
                {"key": "user.update", "description": "Update user information"},
                {"key": "user.delete", "description": "Delete users"},
                {"key": "user.admin", "description": "Full user administration"},
                
                # User nested permissions
                {"key": "user.roles.read", "description": "View user roles"},
                {"key": "user.roles.update", "description": "Update user roles"},
                {"key": "user.activity.read", "description": "View user activity logs"},
                
                # Role permissions
                {"key": "role.create", "description": "Create new roles"},
                {"key": "role.read", "description": "View role details"},
                {"key": "role.update", "description": "Update role information"},
                {"key": "role.delete", "description": "Delete roles"},
                {"key": "role.assign", "description": "Assign roles to users"},
                {"key": "role.admin", "description": "Full role administration"},
                
                # Department permissions
                {"key": "department.create", "description": "Create new departments"},
                {"key": "department.read", "description": "View department details"},
                {"key": "department.update", "description": "Update department information"},
                {"key": "department.delete", "description": "Delete departments"},
                {"key": "department.admin", "description": "Full department administration"},
                
                # System permissions
                {"key": "system.admin", "description": "System administration access"},
            ]

            # Create permissions using PermissionService
            created_permissions = []
            for perm_data in permissions_data:
                try:
                    result = await permission_service.create_permission(
                        key=perm_data["key"],
                        description=perm_data["description"],
                        account_id=account_id
                    )
                    if result.success and result.data:
                        created_permissions.append(result.data)
                        logger.info(f"Created permission: {perm_data['key']}")
                    else:
                        logger.warning(f"Failed to create permission {perm_data['key']}: {result.message}")
                except Exception as e:
                    # Permission already exists or error, continue
                    logger.warning(f"Could not create permission {perm_data['key']}: {e}")
                    continue

            # Create or get Admin role using RoleService
            admin_role = None
            try:
                admin_role = await role_service.create_role(
                    name="Admin",
                    account_id=account_id,
                    description="Full administrative access to the account"
                )
                logger.info(f"✅ Created new Admin role with ID: {admin_role.id} for account: {account_id}")
            except Exception as create_error:
                logger.debug(f"Admin role creation failed (likely already exists): {create_error}")
                # Try to get existing Admin role
                try:
                    logger.info(f"🔍 Searching for existing Admin role in account: {account_id}")
                    roles_list = await role_service.list_roles(account_id)
                    logger.info(f"📋 Found {len(roles_list) if roles_list else 0} roles in account")

                    if roles_list:
                        for role in roles_list:
                            logger.debug(f"  - Role: {role.name} (ID: {role.id})")
                            if role.name == 'Admin':
                                admin_role = role
                                logger.info(f"✅ Retrieved existing Admin role: {role.id}")
                                # Log current permissions on the role
                                if hasattr(role, 'role_permissions'):
                                    perm_count = len(role.role_permissions) if role.role_permissions else 0
                                    logger.info(f"📊 Admin role currently has {perm_count} permissions assigned")
                                break

                    if not admin_role:
                        logger.error(f"❌ Admin role not found among {len(roles_list)} roles")
                except Exception as e:
                    logger.error(f"❌ Failed to retrieve Admin role: {e}", exc_info=True)

            # Ensure Admin role has all necessary permissions
            if admin_role:
                logger.info(f"🔐 Starting permission assignment for Admin role: {admin_role.id}")

                # If we didn't create new permissions, fetch existing ones
                all_permissions = created_permissions if created_permissions else []
                logger.info(f"📝 Newly created permissions: {len(all_permissions)}")

                # If no permissions were created (existing account), get them from the database
                if not all_permissions:
                    try:
                        logger.info(f"🔍 No new permissions created, fetching existing permissions for account: {account_id}")
                        # Use the repository directly to get permissions for the account
                        from core_platform.repositories.core.permission import PermissionRepository
                        perm_repo = PermissionRepository(self.session)
                        all_permissions = await perm_repo.find_by_account(account_id)
                        if all_permissions:
                            logger.info(f"✅ Found {len(all_permissions)} existing permissions for account")
                            # Log first few permission keys for debugging
                            sample_perms = [p.key for p in all_permissions[:5] if hasattr(p, 'key')]
                            logger.debug(f"  Sample permissions: {sample_perms}")
                        else:
                            logger.warning(f"⚠️ No permissions found for account: {account_id}")
                    except Exception as e:
                        logger.error(f"❌ Failed to fetch existing permissions: {e}", exc_info=True)

                # Assign permissions to Admin role if it doesn't have them
                if all_permissions:
                    logger.info(f"🔧 Assigning {len(all_permissions)} permissions to Admin role")
                    permissions_assigned = 0
                    permissions_failed = 0
                    permissions_skipped = 0

                    for permission in all_permissions:
                        try:
                            # Use the correct method: add_permission_to_role with permission key
                            perm_key = permission.key if hasattr(permission, 'key') else permission.get('key')
                            if perm_key:
                                success = await role_service.add_permission_to_role(admin_role.id, perm_key)
                                if success:
                                    permissions_assigned += 1
                                    logger.debug(f"  ✅ Assigned: {perm_key}")
                                else:
                                    permissions_skipped += 1
                                    logger.debug(f"  ⏭️ Skipped (already assigned): {perm_key}")
                            else:
                                logger.warning(f"  ⚠️ Permission object missing 'key' attribute")
                        except Exception as e:
                            permissions_failed += 1
                            logger.debug(f"  ❌ Failed to assign permission: {e}")

                    logger.info(f"📊 Permission assignment complete:")
                    logger.info(f"  - ✅ Newly assigned: {permissions_assigned}")
                    logger.info(f"  - ⏭️ Already assigned: {permissions_skipped}")
                    logger.info(f"  - ❌ Failed: {permissions_failed}")
                    logger.info(f"  - 📊 Total on role: {permissions_assigned + permissions_skipped}")
                else:
                    logger.warning(f"⚠️ No permissions available to assign to Admin role")
            else:
                logger.error(f"❌ Admin role is None, cannot assign permissions")

            # Create Member role using RoleService
            member_role = None
            try:
                member_role = await role_service.create_role(
                    name="Member",
                    account_id=account_id,
                    description="Basic member access"
                )
                logger.info(f"Created Member role for account {account_id}")
            except Exception:
                logger.debug("Member role already exists")
                # Try to get existing Member role using role service
                try:
                    # Get existing Member role through the role service
                    roles_result = await role_service.list_roles(account_id)
                    if roles_result.success and roles_result.data:
                        for role in roles_result.data.get('roles', []):
                            if role.get('name') == 'Member':
                                member_role = type('Role', (), {'id': role.get('id')})()
                                break
                except Exception as e:
                    logger.warning(f"Could not retrieve Member role: {e}")

            # Assign Admin role to the user
            admin_info = {}
            has_admin_role = False

            logger.info(f"👤 Assigning Admin role to user: {user_id}")
            if admin_role:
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
            else:
                logger.error(f"❌ Cannot assign role - Admin role is None")

            if not has_admin_role:
                logger.warning(f"⚠️ User {user_id} was not assigned Admin role - they will have limited permissions")

            rbac_summary = {
                "permissions_created": len(created_permissions),
                "permissions": [p.key for p in created_permissions] if created_permissions else [],
                "roles_created": 2 if admin_role else 0,
                "admin_role_assigned": has_admin_role,
                "admin_role_id": str(admin_role.id) if admin_role else None
            }

            # Commit the transaction
            await self.session.commit()
            logger.info(f"Account setup completed: {setup_account_id}")

            # Fetch user's roles and permissions AFTER role assignment
            user_roles = []
            user_permissions = []
            logger.info(f"🎭 Fetching user roles and permissions for token generation")

            try:
                # Get user's roles after admin role assignment
                logger.info(f"📋 Getting user roles for user: {user_id}")
                user_role_result = await user_role_service.get_user_roles(user_id)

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
                            admin_role_full = await role_service.get_role(admin_role.id)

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

            # Get user email for token
            from core_platform.services.core.user_service import UserService
            user_service = UserService(self.session)
            user = await user_service.get_user_by_id(user_id)
            user_email = user.email if user else ""

            # Get user's workspace for token (if they have one)
            workspace_id = None
            workspace_slug = None
            try:
                from core_platform.repositories.core.workspace_membership import WorkspaceMembershipRepository
                from core_platform.repositories.core.workspace import WorkspaceRepository

                membership_repo = WorkspaceMembershipRepository(self.session)
                workspace_repo = WorkspaceRepository(self.session)

                # Get user's workspace memberships
                memberships = await membership_repo.list_workspaces_for_user(user_id)

                # Find the first workspace that belongs to this account
                for membership in memberships:
                    workspace = await workspace_repo.get_by_id(membership.workspace_id)
                    if workspace and workspace.account_id == setup_account_id:
                        workspace_id = workspace.id
                        workspace_slug = workspace.slug
                        logger.info(f"Found workspace for setup token: {workspace_id} ({workspace_slug})")
                        break

                if not workspace_id:
                    # If no workspace found, try to get the default workspace for the account
                    default_workspace = await workspace_repo.get_by_slug("default", setup_account_id)
                    if default_workspace:
                        workspace_id = default_workspace.id
                        workspace_slug = default_workspace.slug
                        logger.info(f"Using default workspace for setup token: {workspace_id} ({workspace_slug})")
                    else:
                        logger.info(f"No workspace found for user {user_id} in account {setup_account_id}")
            except Exception as e:
                logger.warning(f"Could not get workspace for token: {e}")

            # Create new token with updated account info and permissions
            logger.info(f"🎫 Creating JWT token for user: {user_id}")
            token_service = TokenService()
            token_claims = {
                "email": user_email,
                "account_id": str(setup_account_id),
                "account_slug": setup_account_slug,
                "account_status": setup_account_status,
                "roles": user_roles,
                "permissions": user_permissions[:20] if user_permissions else []  # Limit to first 20 for token size
            }

            logger.info(f"📋 Token claims prepared:")
            logger.info(f"  - Email: {user_email}")
            logger.info(f"  - Account: {setup_account_slug} ({setup_account_id})")
            logger.info(f"  - Roles in token: {token_claims['roles']}")
            logger.info(f"  - Permissions in token: {len(token_claims['permissions'])}")
            if not token_claims['permissions']:
                logger.warning(f"⚠️ TOKEN HAS NO PERMISSIONS - User will not be able to access protected endpoints!")

            # Include workspace info if available
            if workspace_id:
                token_claims["workspace_id"] = str(workspace_id)
                token_claims["workspace_slug"] = workspace_slug
                logger.info(f"  - Workspace: {workspace_slug} ({workspace_id})")

            access_token = token_service.create_token(
                user_id=str(user_id),
                claims=token_claims,
            )
            logger.info(f"✅ JWT token created successfully")

            # Re-fetch account after commit to avoid lazy loading issues
            account_fresh = await account_repo.get_by_id(setup_account_id)

            return {
                "account": account_fresh,
                "tokens": {"access_token": access_token},
                "admin_info": admin_info,
                "rbac_summary": rbac_summary,
                "user_roles": user_roles,
                "user_permissions": user_permissions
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
