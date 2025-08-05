"""
Account Router

FastAPI endpoints for account management.
"""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from assistants.core.services.account_service import AccountService
from assistants.core.schemas.account_schema import (
    AccountCreateRequest,
    AccountResponse,
    AccountUpdateRequest,
)
from core_platform.db.async_session import get_async_db
from core_platform.entities.core import AccountStatus

router = APIRouter(prefix="/accounts", tags=["accounts"])


def get_account_service(db: AsyncSession = Depends(get_async_db)) -> AccountService:
    """Dependency to get account service."""
    return AccountService(db)


@router.post("/", response_model=AccountResponse, status_code=201)
async def create_account(
    request: AccountCreateRequest,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """
    Create a new account.
    
    Creates an account with default configurations for:
    - Notification settings
    - Integration settings
    - Billing settings
    - Feature flags
    - Compliance settings
    """
    return await service.create_account(request)


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Get account by ID."""
    account = await service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.patch("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: UUID,
    request: AccountUpdateRequest,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Update account details."""
    account = await service.update_account(account_id, request)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.get("/", response_model=List[AccountResponse])
async def list_accounts(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[AccountStatus] = None,
    service: AccountService = Depends(get_account_service),
) -> List[AccountResponse]:
    """
    List accounts with pagination.
    
    Args:
        skip: Number of records to skip
        limit: Maximum records to return (max 1000)
        status: Filter by account status
    """
    return await service.list_accounts(skip=skip, limit=limit, status=status)


@router.get("/search", response_model=List[AccountResponse])
async def search_accounts(
    q: str = Query(..., min_length=1),
    limit: int = Query(50, ge=1, le=200),
    service: AccountService = Depends(get_account_service),
) -> List[AccountResponse]:
    """
    Search accounts by name or slug.
    
    Args:
        q: Search query (searches in name and slug)
        limit: Maximum results to return
    """
    return await service.search_accounts(q, limit=limit)


@router.post("/{account_id}/deactivate", response_model=AccountResponse)
async def deactivate_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Deactivate an account."""
    account = await service.deactivate_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.post("/{account_id}/reactivate", response_model=AccountResponse)
async def reactivate_account(
    account_id: UUID,
    service: AccountService = Depends(get_account_service),
) -> AccountResponse:
    """Reactivate an account."""
    account = await service.reactivate_account(account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account