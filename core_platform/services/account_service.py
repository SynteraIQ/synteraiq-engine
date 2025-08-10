"""
Account Service

Business logic layer for account management.
Follows the standard service pattern with repository usage.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories import AccountRepository, WorkspaceRepository
from core_platform.entities.core import (
    Account, AccountStatus, AccountType,
    Workspace, WorkspaceType
)
from core_platform.services.base import BaseService


class AccountService(BaseService):
    """
    Service layer for account management.
    
    Handles:
    - Account CRUD operations
    - Default workspace creation
    - Account status management
    - Multi-tenancy setup
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize account service.
        
        Args:
            session: Async database session
        """
        super().__init__(session)
        self.account_repo = AccountRepository(session)
        self.workspace_repo = WorkspaceRepository(session)

    async def create_account(
        self,
        name: str,
        slug: str,
        display_name: str,
        account_type: AccountType = AccountType.BUSINESS,
        description: Optional[str] = None,
        country: Optional[str] = None,
        timezone: str = "UTC",
        currency: str = "USD",
        meta_data: Optional[Dict[str, Any]] = None,
        create_default_workspaces: bool = True
    ) -> Account:
        """
        Create a new account with default configurations and workspaces.
        
        Creates default workspaces based on account type:
        - INDIVIDUAL: Single "Personal" workspace
        - BUSINESS: "General", "Finance", "Operations" workspaces
        - ENTERPRISE: Department-based workspaces + "Corporate"
        
        Args:
            name: Legal/system name
            slug: URL-safe identifier
            display_name: Display name for UI
            account_type: Type of account
            description: Optional description
            country: Optional country code
            timezone: Timezone (default UTC)
            currency: Base currency (default USD)
            meta_data: Optional metadata
            create_default_workspaces: Whether to create default workspaces
            
        Returns:
            Created account
            
        Raises:
            ValueError: If slug already exists
        """
        self.log_operation("create", "account")
        
        # Validate required fields
        self.validate_required_fields(
            {"name": name, "slug": slug, "display_name": display_name},
            ["name", "slug", "display_name"]
        )
        
        async with self.transaction():
            # Create the account
            account = await self.account_repo.create_account(
                name=name,
                slug=slug,
                display_name=display_name,
                account_type=account_type,
                description=description,
                country=country,
                timezone=timezone,
                currency=currency,
                meta_data=meta_data or {},
                status=AccountStatus.ACTIVE
            )
            
            # Create default workspaces if requested
            if create_default_workspaces:
                await self._create_default_workspaces(account)
            
            self.logger.info(f"Created account {account.slug} with ID {account.id}")
            return account
    
    async def _create_default_workspaces(self, account: Account) -> List[Workspace]:
        """
        Create default workspaces based on account type.
        
        Args:
            account: The newly created account
            
        Returns:
            List of created workspaces
        """
        default_configs = self._get_default_workspace_configs(account.type)
        workspaces = []
        
        for config in default_configs:
            workspace = await self.workspace_repo.create_workspace(
                account_id=account.id,
                name=config["name"],
                slug=config["slug"],
                workspace_type=config.get("type", WorkspaceType.TEAM),
                description=config.get("description"),
                meta_data=config.get("meta_data", {})
            )
            workspaces.append(workspace)
            self.logger.debug(f"Created default workspace {workspace.slug} for account {account.slug}")
        
        return workspaces
    
    def _get_default_workspace_configs(self, account_type: AccountType) -> List[Dict[str, Any]]:
        """
        Get default workspace configurations based on account type.
        
        Args:
            account_type: Type of account
            
        Returns:
            List of workspace configurations
        """
        if account_type == AccountType.INDIVIDUAL:
            return [
                {
                    "name": "Personal",
                    "slug": "personal",
                    "type": WorkspaceType.PERSONAL,
                    "description": "Personal workspace",
                    "meta_data": {"is_default": True}
                }
            ]
        elif account_type == AccountType.BUSINESS:
            return [
                {
                    "name": "General",
                    "slug": "general",
                    "type": WorkspaceType.TEAM,
                    "description": "General team workspace",
                    "meta_data": {"is_default": True}
                },
                {
                    "name": "Finance",
                    "slug": "finance",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Finance department workspace"
                },
                {
                    "name": "Operations",
                    "slug": "operations",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Operations department workspace"
                }
            ]
        elif account_type == AccountType.ENTERPRISE:
            return [
                {
                    "name": "Corporate",
                    "slug": "corporate",
                    "type": WorkspaceType.ORGANIZATION,
                    "description": "Corporate-wide workspace",
                    "meta_data": {"is_default": True}
                },
                {
                    "name": "Finance",
                    "slug": "finance",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Finance department workspace"
                },
                {
                    "name": "Engineering",
                    "slug": "engineering",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Engineering department workspace"
                },
                {
                    "name": "Operations",
                    "slug": "operations",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Operations department workspace"
                },
                {
                    "name": "HR",
                    "slug": "hr",
                    "type": WorkspaceType.DEPARTMENT,
                    "description": "Human Resources workspace"
                }
            ]
        else:
            return []
    
    async def get_account(self, account_id: UUID) -> Optional[Account]:
        """
        Get account by ID.
        
        Args:
            account_id: Account ID
            
        Returns:
            Account if found
        """
        self.log_operation("get", "account", str(account_id))
        return await self.account_repo.get_by_id(account_id)
    
    async def get_account_by_slug(self, slug: str) -> Optional[Account]:
        """
        Get account by slug.
        
        Args:
            slug: Account slug
            
        Returns:
            Account if found
        """
        self.log_operation("get_by_slug", "account", slug)
        return await self.account_repo.get_by_slug(slug)
    
    async def update_account(
        self,
        account_id: UUID,
        name: Optional[str] = None,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        timezone: Optional[str] = None,
        currency: Optional[str] = None,
        country: Optional[str] = None,
        meta_data: Optional[Dict[str, Any]] = None
    ) -> Optional[Account]:
        """
        Update account details.
        
        Args:
            account_id: Account ID
            name: Optional new name
            display_name: Optional new display name
            description: Optional new description
            timezone: Optional new timezone
            currency: Optional new currency
            country: Optional new country
            meta_data: Optional new metadata
            
        Returns:
            Updated account if found
        """
        self.log_operation("update", "account", str(account_id))
        
        update_data = {}
        if name is not None:
            update_data["name"] = name
        if display_name is not None:
            update_data["display_name"] = display_name
        if description is not None:
            update_data["description"] = description
        if timezone is not None:
            update_data["timezone"] = timezone
        if currency is not None:
            update_data["currency"] = currency
        if country is not None:
            update_data["country"] = country
        if meta_data is not None:
            update_data["meta_data"] = meta_data
        
        if not update_data:
            return await self.get_account(account_id)
        
        async with self.transaction():
            return await self.account_repo.update_account(account_id, **update_data)
    
    async def update_account_status(
        self,
        account_id: UUID,
        status: AccountStatus,
        reason: Optional[str] = None
    ) -> Optional[Account]:
        """
        Update account status with audit trail.
        
        Args:
            account_id: Account ID
            status: New status
            reason: Optional reason for status change
            
        Returns:
            Updated account if found
        """
        self.log_operation("update_status", "account", str(account_id))
        
        account = await self.get_account(account_id)
        if not account:
            return None
        
        # Track status change in metadata
        meta_data = account.meta_data or {}
        meta_data["status_history"] = meta_data.get("status_history", [])
        meta_data["status_history"].append({
            "from": account.status.value if account.status else None,
            "to": status.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reason": reason
        })
        
        async with self.transaction():
            return await self.account_repo.update_account(
                account_id,
                status=status,
                meta_data=meta_data
            )
    
    async def list_accounts(
        self,
        skip: int = 0,
        limit: int = 100,
        status: Optional[AccountStatus] = None,
        account_type: Optional[AccountType] = None,
        country: Optional[str] = None
    ) -> List[Account]:
        """
        List accounts with filters.
        
        Args:
            skip: Number of records to skip
            limit: Maximum records to return
            status: Optional status filter
            account_type: Optional type filter
            country: Optional country filter
            
        Returns:
            List of accounts
        """
        self.log_operation("list", "accounts")
        
        filters = {}
        if status:
            filters["status"] = status
        if account_type:
            filters["type"] = account_type
        if country:
            filters["country"] = country
        
        return await self.account_repo.list(skip, limit, filters)
    
    async def search_accounts(
        self,
        query: str,
        limit: int = 50
    ) -> List[Account]:
        """
        Search accounts by name or slug.
        
        Args:
            query: Search query
            limit: Maximum results
            
        Returns:
            List of matching accounts
        """
        self.log_operation("search", "accounts")
        return await self.account_repo.search(query, limit)
    
    async def delete_account(
        self,
        account_id: UUID,
        soft: bool = True
    ) -> bool:
        """
        Delete an account.
        
        Args:
            account_id: Account ID
            soft: Whether to soft delete (default True)
            
        Returns:
            True if deleted, False if not found
        """
        self.log_operation("delete", "account", str(account_id))
        
        async with self.transaction():
            if soft:
                return await self.account_repo.delete(account_id)
            else:
                # Hard delete would need to cascade delete all related data
                # This is dangerous and should be restricted
                raise NotImplementedError("Hard delete not implemented for safety")
    
    async def get_account_statistics(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get statistics for an account.
        
        Args:
            account_id: Account ID
            
        Returns:
            Dictionary with account statistics
        """
        self.log_operation("get_statistics", "account", str(account_id))
        
        account = await self.get_account(account_id)
        if not account:
            return {}
        
        # Get workspaces
        workspaces = await self.workspace_repo.get_by_account(account_id)
        
        return {
            "account_id": str(account_id),
            "name": account.name,
            "type": account.type.value if account.type else None,
            "status": account.status.value if account.status else None,
            "workspace_count": len(workspaces),
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "workspaces": [
                {
                    "id": str(ws.id),
                    "name": ws.name,
                    "slug": ws.slug,
                    "type": ws.type.value if ws.type else None
                }
                for ws in workspaces
            ]
        }