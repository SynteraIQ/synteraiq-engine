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
from core_platform.repositories import RoleRepository, PermissionRepository, UserRoleRepository
from core_platform.services.workflow.management.template_service import WorkflowTemplateService
from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
from core_platform.services.token_service import TokenService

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
    
    async def setup_account_with_workspace(
        self,
        *,
        account_id: UUID,
        user_id: UUID,
        workspace_name: str,
        company_name: Optional[str] = None,
        company_slug: Optional[str] = None,
        workspace_admin_emails: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Complete account setup by creating workspace and activating account.
        
        This is the new simplified approach that:
        1. Updates account information (company name/slug if provided)
        2. Creates workspace with RBAC using WorkspaceService  
        3. Activates account
        4. Returns tokens and setup info
        
        This separates account activation from workspace creation concerns.
        """
        logger.info(f"Setting up account {account_id} with workspace '{workspace_name}'")
        
        async with async_session() as session:
            from core_platform.services.core.workspace_service import WorkspaceService
            
            account_repo = AccountRepository(session)
            workspace_service = WorkspaceService(session)
            
            try:
                # 1. Get account
                account = await account_repo.get_by_id(account_id)
                if not account:
                    raise ResourceNotFoundException("Account not found")
                
                progress = []
                
                # 2. Update account info if provided
                update_fields = {}
                if company_name:
                    update_fields["name"] = company_name
                    update_fields["display_name"] = company_name
                if company_slug:
                    # Ensure slug uniqueness
                    final_slug = await account_repo.generate_unique_slug(company_slug)
                    update_fields["slug"] = final_slug
                
                if update_fields:
                    account = await account_repo.update_by_id(account_id, **update_fields)
                    progress.append({"step": "account_updated", "status": "done", "fields": list(update_fields.keys())})
                
                # 3. Create workspace with full RBAC setup
                workspace_result = await workspace_service.setup_workspace_with_rbac(
                    account_id=account_id,
                    owner_user_id=user_id,
                    workspace_name=workspace_name,
                    description="Primary workspace",
                    is_default=True,
                    admin_emails=workspace_admin_emails
                )
                
                if not workspace_result.success:
                    raise Exception(f"Workspace setup failed: {workspace_result.message}")
                
                workspace_data = workspace_result.data
                workspace = workspace_data["workspace"]
                progress.extend(workspace_data["progress"])
                
                # 4. Activate account
                account = await account_repo.update_by_id(account_id, status=ACCOUNT_STATUS_ACTIVE)
                await session.commit()
                progress.append({"step": "account_activated", "status": "done"})
                
                # 5. Create token with workspace claim
                token_service = TokenService()
                access_token = token_service.create_token(
                    user_id=str(user_id),
                    claims={
                        "email": account.primary_email,
                        "account_id": str(account.id),
                        "account_slug": account.slug,
                        "account_status": account.status,
                        "workspace_id": str(workspace.id),
                        "workspace_slug": workspace.slug,
                    },
                )
                
                logger.info(f"Account setup completed successfully: {account.id}")
                
                return {
                    "account": account,
                    "workspace": workspace,
                    "roles": workspace_data["roles"],
                    "admin_users": workspace_data.get("admin_users", []),
                    "progress": progress,
                    "tokens": {"access_token": access_token},
                    "seeded": True
                }
                
            except Exception as e:
                logger.error(f"Account setup failed: {e}", exc_info=True)
                await session.rollback()
                raise

    async def complete_account_setup(
        self,
        *,
        account_id: UUID,
        company_name: Optional[str] = None,
        company_slug: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Complete account setup - simplified version that only handles account activation.
        
        This method:
        1. Updates account information (company name/slug if provided)
        2. Activates the account
        3. Returns updated account and tokens
        
        NO workspace creation - that's handled separately by workspace endpoints.
        """
        logger.info(f"Completing account setup for {account_id}")
        
        async with async_session() as session:
            account_repo = AccountRepository(session)
            
            try:
                # Get account
                account = await account_repo.get_by_id(account_id)
                if not account:
                    raise ResourceNotFoundException("Account not found")
                
                # Update account info if provided
                update_fields = {}
                if company_name:
                    update_fields["name"] = company_name
                    update_fields["display_name"] = company_name
                if company_slug:
                    # Ensure slug uniqueness
                    final_slug = await account_repo.generate_unique_slug(company_slug)
                    update_fields["slug"] = final_slug
                
                # Always activate the account
                update_fields["status"] = ACCOUNT_STATUS_ACTIVE
                
                # Update account
                account = await account_repo.update_by_id(account_id, **update_fields)
                await session.commit()
                
                logger.info(f"Account setup completed: {account.id}")
                
                # Create new token with updated account info
                token_service = TokenService()
                access_token = token_service.create_token(
                    user_id=str(account.created_by) if hasattr(account, 'created_by') else None,
                    claims={
                        "email": account.primary_email,
                        "account_id": str(account.id),
                        "account_slug": account.slug,
                        "account_status": account.status,
                    },
                )
                
                return {
                    "account": account,
                    "tokens": {"access_token": access_token}
                }
                
            except Exception as e:
                logger.error(f"Account setup failed: {e}", exc_info=True)
                await session.rollback()
                raise
    
    # OLD DEPRECATED METHOD - kept for reference, will be removed later
    async def complete_account_setup_OLD_DEPRECATED(
        self,
        *,
        account_id: UUID,
        user_id: UUID,
        workspace_name: str,
        company_name: Optional[str] = None,
        company_slug: Optional[str] = None,
        workspace_admin_emails: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Create first workspace, seed RBAC idempotently, activate account."""
        async with async_session() as session:
            account_repo = AccountRepository(session)
            ws_repo = WorkspaceRepository(session)
            role_repo = RoleRepository(session)
            perm_repo = PermissionRepository(session)
            user_repo = UserRepository(session)
            user_role_repo = UserRoleRepository(session)

            account = await account_repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException("Account not found")

            progress: List[Dict[str, Any]] = []

            # Update account name/slug if provided
            update_fields: Dict[str, Any] = {}
            if company_name:
                update_fields["name"] = company_name
                update_fields["display_name"] = company_name
            if company_slug:
                update_fields["slug"] = await account_repo.generate_unique_slug(company_slug)
            if update_fields:
                account = await account_repo.update_by_id(account_id, **update_fields)
                progress.append({"step": "account_updated", "status": "done"})

            # Create first workspace if none exists
            ws_slug = await self._unique_workspace_slug(ws_repo, account_id, workspace_name)
            workspace = await ws_repo.create(
                account_id=account_id,
                name=workspace_name,
                slug=ws_slug,
                description="Primary workspace",
                is_default=True,
            )
            progress.append({"step": "workspace_created", "status": "done", "workspace_id": str(workspace.id)})

            # Seed baseline permissions (idempotent) - add account_id to each permission
            perms = [
                {"key": "account.admin", "description": "Account administration", "account_id": account_id},
                {"key": "account.read", "account_id": account_id},
                {"key": "account.update", "account_id": account_id},
                {"key": "user.admin", "account_id": account_id},
                {"key": "user.create", "account_id": account_id},
                {"key": "user.read", "account_id": account_id},
                {"key": "user.update", "account_id": account_id},
                {"key": "workspace.admin", "account_id": account_id},
                {"key": "workspace.create", "account_id": account_id},
                {"key": "workspace.read", "account_id": account_id},
                {"key": "workspace.update", "account_id": account_id},
            ]
            await perm_repo.bulk_create_permissions(perms)
            progress.append({"step": "baseline_permissions_seeded", "status": "done", "count": len(perms)})

            # Get permission ids
            def _perm_id(key: str) -> UUID:
                return session.execute  # placeholder type hint

            # Create roles if missing
            async def _ensure_role(name: str, slug: str, keys: List[str]) -> UUID:
                existing = await role_repo.get_by_slug(slug, account_id)
                if existing:
                    role_id = existing.id
                else:
                    role = await role_repo.create(account_id=account_id, name=name, slug=slug, description=f"{name} role", is_system=True)
                    role_id = role.id
                # Attach permissions
                # Fetch Permission entities by keys
                perm_entities = []
                res = await session.execute(
                    sa.select(perm_repo.model).where(perm_repo.model.key.in_(keys))
                )
                perm_entities = list(res.scalars().all())
                for p in perm_entities:
                    await role_repo.add_permission(role_id, p.id)
                return role_id

            import sqlalchemy as sa
            owner_perms = [
                "account.admin", "account.read", "account.update",
                "user.admin", "user.create", "user.read", "user.update",
                "workspace.admin", "workspace.create", "workspace.read", "workspace.update",
            ]
            ws_admin_perms = [
                "workspace.admin", "workspace.create", "workspace.read", "workspace.update", "user.read"
            ]
            member_perms = ["workspace.read"]

            owner_role_id = await _ensure_role("Account Owner", "account_owner", owner_perms)
            ws_admin_role_id = await _ensure_role("Workspace Admin", "workspace_admin", ws_admin_perms)
            member_role_id = await _ensure_role("Member", "member", member_perms)
            progress.append({"step": "baseline_roles_seeded", "status": "done", "roles": ["account_owner","workspace_admin","member"]})

            # Assign current user as account owner
            await user_role_repo.assign_role(user_id=user_id, role_id=owner_role_id, account_id=account_id)
            progress.append({"step": "owner_assigned", "status": "done", "user_id": str(user_id)})

            # Optional: assign workspace admins by email
            if workspace_admin_emails:
                for email in workspace_admin_emails:
                    email_l = (email or "").strip().lower()
                    if not email_l:
                        continue
                    existing = await user_repo.get_by_email(email_l)
                    if not existing:
                        # create minimal user with temp password
                        temp_user = await user_repo.create_user(
                            email=email_l,
                            first_name=email_l.split("@")[0],
                            last_name="",
                            status="active",
                            meta_data={"created_as": "workspace_admin", "account_id": str(account_id)},
                        )
                        existing = temp_user
                    await user_role_repo.assign_role(user_id=existing.id, role_id=ws_admin_role_id, account_id=account_id, workspace_id=workspace.id)
                progress.append({"step": "workspace_admins_assigned", "status": "done", "count": len(workspace_admin_emails)})

            # Create core workflow templates once per account (idempotent)
            try:
                tmpl_service = WorkflowTemplateService(session)
                await tmpl_service.create_core_templates(account_id=account_id, created_by=user_id)
                progress.append({"step": "templates_seeded", "status": "done"})
            except Exception as tmpl_ex:
                logger.warning(f"Template seeding skipped/failed: {tmpl_ex}")
                progress.append({"step": "templates_seeded", "status": "skipped", "error": str(tmpl_ex)})

            # Create initial workflow definitions for this workspace from templates (best-effort)
            # TODO: Fix workflow definition creation - temporarily disabled
            try:
                logger.info(f"Skipping workflow definition creation - needs debugging")
                progress.append({"step": "definitions_seeded", "status": "skipped", "reason": "temporarily_disabled_for_debugging"})
            except Exception as defs_ex:
                logger.warning(f"Definition seeding container failed: {defs_ex}")
                progress.append({"step": "definitions_seeded", "status": "skipped", "error": str(defs_ex)})

            # Activate account
            account = await account_repo.update_by_id(account_id, status=ACCOUNT_STATUS_ACTIVE)
            await session.commit()

            # Optionally create token with workspace claim
            token_service = TokenService()
            access_token = token_service.create_token(
                user_id=str(user_id),
                claims={
                    "account_id": str(account_id),
                    "account_slug": account.slug,
                    "workspace_id": str(workspace.id),
                    "workspace_slug": workspace.slug,
                    "account_status": account.status,
                },
            )

            progress.append({"step": "account_activated", "status": "done"})

            return {"account": account, "workspace": workspace, "access_token": access_token, "progress": progress}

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
