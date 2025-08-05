from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.schemas.core.account import AccountResponse
from api.services.core.account_service import AccountService

router = APIRouter(tags=["accounts"])


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(account_id: UUID, db: Session = Depends(get_db)):
    """Get account by ID"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        )
    return account


@router.get("/slug/{slug}", response_model=AccountResponse)
async def get_account_by_slug(slug: str, db: Session = Depends(get_db)):
    """Get account by slug"""
    service = AccountService(db)
    account = service.get_account_by_slug(slug)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        )
    return account


@router.get("/{account_id}/stats")
async def get_account_stats(account_id: UUID, db: Session = Depends(get_db)):
    """Get basic account statistics"""
    service = AccountService(db)
    stats = service.get_account_stats(account_id)
    if not stats:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        )
    return stats
