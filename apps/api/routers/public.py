from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional

from apps.api.db.database import get_db
from apps.api.services.account_service import AccountService
from apps.api.schemas.account import AccountSignupRequestCreate, AccountSignupRequestResponse

router = APIRouter()


@router.post("/signup", response_model=AccountSignupRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_signup_request(
    request_data: AccountSignupRequestCreate,
    db: Session = Depends(get_db)
):
    """Create a new signup request (public endpoint)"""
    service = AccountService(db)
    try:
        signup_request = service.create_signup_request(request_data)
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "message": "SynteraIQ Engine API is running"} 