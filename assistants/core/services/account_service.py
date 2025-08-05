"""
Account Service

Business logic layer for account management.
"""

from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.data_layer import AccountRepository
from core_platform.entities.core import Account, AccountStatus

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
        Create a new account with default configurations.
        
        Args:
            request: Account creation request
            
        Returns:
            Created account response
        """
        account = await self.repository.create(
            name=request.name,
            slug=request.slug,
            display_name=request.display_name,
            account_type=request.account_type,
            description=request.description,
            meta_data=request.meta_data,
        )
        
        return AccountResponse.from_entity(account)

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