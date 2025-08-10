"""
Account Service

Business logic layer for account management.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories import AccountRepository
from core_platform.entities.core import (
    Account, AccountStatus, AccountType,
    Workspace, WorkspaceType
)

from ..schemas.account_schema import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
)


class AccountService:
    """Service layer for account management."""

    def __init__(self, session: AsyncSession):
        self.repository = AccountRepository(session)

    async def create_account(
        self, request: AccountCreateRequest
    ) -> AccountResponse:
        """
        Create a new account with default configurations and workspaces.
        
        Creates default workspaces based on account type:
        - INDIVIDUAL: Single "Personal" workspace
        - BUSINESS: "Operations", "Finance", "HR" workspaces
        - ENTERPRISE: Department-based workspaces + "Corporate"
        
        Args:
            request: Account creation request
            
        Returns:
            Created account response
        """
        # Create the account
        account = await self.repository.create(
            name=request.name,
            slug=request.slug,
            display_name=request.display_name,
            account_type=request.account_type,
            description=request.description,
            meta_data=request.meta_data,
        )
        
        # Create default workspaces based on account type
        await self._create_default_workspaces(account)
        
        return AccountResponse.from_entity(account)
    
    async def _create_default_workspaces(self, account: Account) -> None:
        """
        Create default workspaces based on account type.
        
        Args:
            account: The newly created account
        """
        session = self.repository.session
        default_workspaces = self._get_default_workspace_config(account.type)
        
        for ws_config in default_workspaces:
            workspace = Workspace(
                id=uuid4(),
                account_id=account.id,
                name=ws_config["name"],
                slug=ws_config["slug"],
                description=ws_config.get("description"),
                type=ws_config.get("type", WorkspaceType.DEPARTMENT),
                metadata={
                    "is_default": True,
                    "created_with_account": True,
                    "purpose": ws_config.get("purpose", "general")
                }
            )
            session.add(workspace)
        
        await session.flush()
    
    def _get_default_workspace_config(self, account_type: AccountType) -> List[Dict[str, Any]]:
        """
        Get default workspace configuration based on account type.
        
        Args:
            account_type: Type of account
            
        Returns:
            List of workspace configurations
        """
        if account_type == AccountType.INDIVIDUAL:
            return [
                {
                    "name": "Personal Workspace",
                    "slug": "personal",
                    "description": "Default personal workspace",
                    "type": WorkspaceType.TEAM,
                    "purpose": "personal"
                }
            ]
        
        elif account_type == AccountType.BUSINESS:
            return [
                {
                    "name": "Operations",
                    "slug": "operations",
                    "description": "Operations and project management",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "operations"
                },
                {
                    "name": "Finance",
                    "slug": "finance",
                    "description": "Financial planning and budgeting",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "finance"
                },
                {
                    "name": "Human Resources",
                    "slug": "hr",
                    "description": "HR and people management",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "hr"
                }
            ]
        
        elif account_type == AccountType.ENTERPRISE:
            return [
                {
                    "name": "Corporate",
                    "slug": "corporate",
                    "description": "Corporate headquarters",
                    "type": WorkspaceType.ORGANIZATION,
                    "purpose": "corporate"
                },
                {
                    "name": "Finance",
                    "slug": "finance",
                    "description": "Financial planning and control",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "finance"
                },
                {
                    "name": "Engineering",
                    "slug": "engineering",
                    "description": "Engineering and R&D",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "engineering"
                },
                {
                    "name": "Operations",
                    "slug": "operations",
                    "description": "Operations and supply chain",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "operations"
                },
                {
                    "name": "Sales & Marketing",
                    "slug": "sales-marketing",
                    "description": "Sales and marketing operations",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "sales"
                },
                {
                    "name": "Human Resources",
                    "slug": "hr",
                    "description": "HR and talent management",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "hr"
                },
                {
                    "name": "Legal & Compliance",
                    "slug": "legal",
                    "description": "Legal affairs and compliance",
                    "type": WorkspaceType.DEPARTMENT,
                    "purpose": "legal"
                }
            ]
        
        # Default fallback
        return [
            {
                "name": "Default Workspace",
                "slug": "default",
                "description": "Default workspace",
                "type": WorkspaceType.DEPARTMENT,
                "purpose": "general"
            }
        ]

    async def get_account(self, account_id: UUID) -> Optional[AccountResponse]:
        """
        Get account by ID.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Account response or None
        """
        account = await self.repository.get_by_id(account_id)
        if not account:
            return None
            
        return AccountResponse.from_entity(account)

    async def update_account(
        self, account_id: UUID, request: AccountUpdateRequest
    ) -> Optional[AccountResponse]:
        """
        Update an existing account.
        
        Args:
            account_id: Account UUID
            request: Update request
            
        Returns:
            Updated account or None
        """
        updates = request.model_dump(exclude_unset=True)
        account = await self.repository.update(account_id, **updates)
        
        if not account:
            return None
            
        return AccountResponse.from_entity(account)

    async def list_accounts(
        self,
        skip: int = 0,
        limit: int = 100,
        status: Optional[AccountStatus] = None,
    ) -> List[AccountResponse]:
        """
        List accounts with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum records to return
            status: Filter by status
            
        Returns:
            List of account responses
        """
        filters = {}
        if status:
            filters["status"] = status
            
        accounts = await self.repository.list(
            skip=skip, limit=limit, filters=filters
        )
        
        return [AccountResponse.from_entity(acc) for acc in accounts]

    async def search_accounts(
        self, query: str, limit: int = 50
    ) -> List[AccountResponse]:
        """
        Search accounts by name or slug.
        
        Args:
            query: Search query
            limit: Maximum results
            
        Returns:
            List of matching accounts
        """
        accounts = await self.repository.search(query, limit)
        return [AccountResponse.from_entity(acc) for acc in accounts]

    async def deactivate_account(self, account_id: UUID) -> Optional[AccountResponse]:
        """
        Deactivate an account.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Updated account or None
        """
        account = await self.repository.update(
            account_id, status=AccountStatus.INACTIVE
        )
        
        if not account:
            return None
            
        return AccountResponse.from_entity(account)

    async def reactivate_account(self, account_id: UUID) -> Optional[AccountResponse]:
        """
        Reactivate an account.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Updated account or None
        """
        account = await self.repository.update(
            account_id, status=AccountStatus.ACTIVE
        )
        
        if not account:
            return None
            
        return AccountResponse.from_entity(account)