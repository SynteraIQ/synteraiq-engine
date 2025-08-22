from __future__ import annotations
from typing import Optional, Dict, Any, List, Tuple
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from core_platform.db.async_session import AsyncSessionLocal as async_session
from core_platform.repositories.account_repository import AccountRepository
from core_platform.repositories.user_repository import UserRepository
from core_platform.repositories.workspace_repository import WorkspaceRepository
from core_platform.repositories.base_repository import BaseRepository

from core_platform.entities.account import Account
from core_platform.entities.user import User
from core_platform.entities.workspace import Workspace
from core_platform.entities.memberships import AccountMembership, WorkspaceMembership
from core_platform.entities.enums import AccountStatus, AccountType, MembershipStatus
from core_platform.exceptions.business import (
    ValidationException,
    DuplicateResourceException,
    ResourceNotFoundException
)


class AccountService:
    """Business logic for Accounts (CRUD/search) + bootstrap admin flow."""

    # ---------- Create ----------

    async def create_account_with_admin(
        self,
        *,
        account_data: Dict[str, Any],
        admin_email: str,
        admin_first_name: str,
        admin_last_name: str,
        admin_password: Optional[str] = None,
        default_workspace_name: Optional[str] = None,
    ) -> Tuple[Account, UUID, UUID, Optional[str]]:
        """
        Orchestrates:
          - Account
          - Default Workspace
          - Admin User (global)
          - AccountMembership (user ↔ account)
          - WorkspaceMembership (user ↔ default workspace)

        Returns: (account, workspace_id, user_id, temp_password_if_generated)
        """
        # Normalize/prepare
        account_name = account_data["name"]
        display_name = account_data.get("display_name") or account_name

        async with async_session() as session:
            account_repo = AccountRepository(session)
            user_repo = UserRepository(session)
            workspace_repo = WorkspaceRepository(session)
            acct_membership_repo = BaseRepository[AccountMembership](AccountMembership, session)
            ws_membership_repo = BaseRepository[WorkspaceMembership](WorkspaceMembership, session)

            # Slug handling (normalize + ensure unique)
            requested_slug = (account_data.get("slug") or account_name).strip()
            final_slug = await account_repo.generate_unique_slug(requested_slug)

            # Check admin existence early (case-insensitive)
            if await user_repo.exists_by_email(admin_email):
                raise DuplicateResourceException(f"User with email '{admin_email}' already exists")

            # Generate temp password if not provided
            temp_password = None
            if not admin_password:
                temp_password = self._generate_temporary_password()
                admin_password = temp_password

            # Transaction
            async with account_repo.transaction():
                try:
                    # 1) Create Account
                    account = await account_repo.create(
                        name=account_name,
                        display_name=display_name,
                        slug=final_slug,
                        description=account_data.get("description"),
                        type=(account_data.get("type") or AccountType.BUSINESS.value),
                        status=AccountStatus.ACTIVE.value,
                        primary_email=account_data.get("primary_email"),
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
                        meta_data=account_data.get("metadata") or {},
                    )

                    # 2) Default Workspace
                    ws_name = default_workspace_name or "Default"
                    ws_slug = await self._unique_workspace_slug(workspace_repo, account.id, ws_name)
                    workspace = await workspace_repo.create(
                        account_id=account.id,
                        name=ws_name,
                        slug=ws_slug,
                        description="Default workspace",
                        is_default=True,
                    )

                    # 3) Admin User (global user; no account_id on users table)
                    user = await user_repo.create(
                        email=admin_email.lower(),
                        first_name=admin_first_name,
                        last_name=admin_last_name,
                        display_name=f"{admin_first_name} {admin_last_name}",
                        status="ACTIVE",
                        email_verified=False,
                        meta_data={"created_as": "account_admin"},
                    )
                    if admin_password:
                        user.set_password(admin_password)
                        await user_repo.flush()

                    # 4) AccountMembership
                    await acct_membership_repo.create(
                        account_id=account.id,
                        user_id=user.id,
                        status=MembershipStatus.ACTIVE.value if hasattr(MembershipStatus, "ACTIVE") else "ACTIVE",
                        meta={},
                    )

                    # 5) WorkspaceMembership
                    await ws_membership_repo.create(
                        workspace_id=workspace.id,
                        user_id=user.id,
                        status=MembershipStatus.ACTIVE.value if hasattr(MembershipStatus, "ACTIVE") else "ACTIVE",
                        meta={},
                    )
                    
                    # CRITICAL: Commit the session!
                    await session.commit()

                    return account, workspace.id, user.id, temp_password

                except IntegrityError as e:
                    await session.rollback()
                    raise DuplicateResourceException(f"Account creation failed: {e}") from e

    # ---------- Read ----------

    async def get_account(self, account_id: UUID) -> Account:
        async with async_session() as session:
            repo = AccountRepository(session)
            account = await repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException(f"Account {account_id} not found")
            return account

    async def get_account_by_slug(self, slug: str) -> Account:
        async with async_session() as session:
            repo = AccountRepository(session)
            account = await repo.get_by_slug(slug)
            if not account:
                raise ResourceNotFoundException(f"Account with slug '{slug}' not found")
            return account

    # ---------- Update ----------

    async def update_account(self, account_id: UUID, update_data: Dict[str, Any]) -> Account:
        """Patch mutable fields only (slug/type/created_at are immutable here)."""
        protected = {"id", "slug", "created_at", "type", "deleted_at"}
        for k in list(update_data.keys()):
            if k in protected:
                update_data.pop(k, None)

        async with async_session() as session:
            repo = AccountRepository(session)
            async with repo.transaction():
                updated = await repo.update_by_id(account_id, **update_data)
                if not updated:
                    raise ResourceNotFoundException(f"Account {account_id} not found")
                return updated

    async def update_account_status(self, account_id: UUID, status: AccountStatus, *, reason: Optional[str] = None) -> Account:
        async with async_session() as session:
            repo = AccountRepository(session)
            account = await repo.get_by_id(account_id)
            if not account:
                raise ResourceNotFoundException(f"Account {account_id} not found")

            # Basic transitions (no TRIAL here; keep minimal)
            if account.status == AccountStatus.DELETED.value:
                raise ValidationException("Cannot transition from DELETED")

            next_status = status.value if hasattr(status, "value") else str(status)

            # append status history in metadata
            meta = dict(account.meta_data or {})
            history = list(meta.get("status_history", []))
            history.append({
                "from_status": account.status,
                "to_status": next_status,
                "reason": reason,
                "at": datetime.now(timezone.utc).isoformat(),
            })
            meta["status_history"] = history

            async with repo.transaction():
                updated = await repo.update_by_id(account_id, status=next_status, meta_data=meta)
                return updated

    # ---------- Lists / Search ----------

    async def search_accounts(
        self,
        *,
        search: Optional[str] = None,
        status: Optional[AccountStatus] = None,
        type: Optional[AccountType] = None,
        created_after: Optional[datetime] = None,
        created_before: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> Tuple[List[Account], int, int]:
        async with async_session() as session:
            repo = AccountRepository(session)
            return await repo.search_accounts(
                search=search,
                status=status,
                type=type,
                created_after=created_after,
                created_before=created_before,
                page=page,
                page_size=page_size,
                order_by=order_by,
                order_desc=order_desc,
            )

    # ---------- Helpers ----------

    async def check_slug_availability(self, slug: str) -> Tuple[bool, List[str]]:
        """Check if slug is available and produce a few suggestions if not."""
        async with async_session() as session:
            repo = AccountRepository(session)
            available = not await repo.exists_by_slug(slug)
            suggestions: List[str] = []
            if not available:
                # use repo’s generator to guarantee uniqueness
                base = slug
                # generate 3 suggestions
                for _ in range(3):
                    suggestion = await repo.generate_unique_slug(base)
                    # change base so we don't loop forever on same suggestion
                    base = base + "-1"
                    suggestions.append(suggestion)
            return available, suggestions

    async def get_account_workspaces_with_counts(
        self,
        account_id: UUID,
        offset: int = 0,
        limit: int = 20,
    ) -> List[Tuple[Workspace, int]]:
        """List workspaces with member counts (active members only)."""
        async with async_session() as session:
            ws_repo = WorkspaceRepository(session)
            workspaces = await ws_repo.list_by_account(account_id, offset, limit)
            results: List[Tuple[Workspace, int]] = []
            for ws in workspaces:
                count = await ws_repo.count_members(ws.id, active_only=True)
                results.append((ws, count))
            return results

    # -- internal helpers --

    def _generate_temporary_password(self, length: int = 12) -> str:
        import secrets, string
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        return ''.join(secrets.choice(alphabet) for _ in range(length))

    async def _unique_workspace_slug(self, ws_repo: WorkspaceRepository, account_id: UUID, base_name: str) -> str:
        import re
        base = re.sub(r"[^a-z0-9-]", "-", base_name.lower()).strip("-")
        candidate = base or "default"
        if not await ws_repo.exists_by_slug(account_id, candidate):
            return candidate
        # try numeric suffixes
        for i in range(1, 11):
            cand = f"{candidate}-{i}"
            if not await ws_repo.exists_by_slug(account_id, cand):
                return cand
        # fallback timestamp
        from datetime import datetime, timezone
        return f"{candidate}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
