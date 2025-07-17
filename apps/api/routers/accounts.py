from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from uuid import UUID

from db.database import get_db
from services.account_service import AccountService
from services.organization_service import OrganizationService
from schemas.account import (
    AccountCreate, AccountUpdate, AccountResponse,
    AccountSignupRequestCreate, AccountSignupRequestUpdate, AccountSignupRequestResponse,
    AccountAdminCreate, AccountAdminResponse,
    AccountInvitationCreate, AccountInvitationResponse,
    AccountListResponse, AccountSignupRequestListResponse, AccountAdminListResponse, AccountInvitationListResponse,
    AccountStatus, SignupRequestStatus
)
from apps.api.models.account import AccountStatus
from apps.api.models.organization import Organization

router = APIRouter(tags=["accounts"])


# ============================================================================
# ACCOUNT MANAGEMENT ENDPOINTS
# ============================================================================

@router.post("/", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(
    account_data: AccountCreate,
    db: Session = Depends(get_db)
):
    """Create a new account"""
    service = AccountService(db)
    try:
        account = service.create_account(account_data)
        return account
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/", response_model=AccountListResponse)
async def list_accounts(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[AccountStatus] = None,
    db: Session = Depends(get_db)
):
    """List accounts with pagination and filtering"""
    service = AccountService(db)
    return service.list_accounts(skip=skip, limit=limit, status=status)


@router.get("/{account_id}", response_model=AccountResponse)
async def get_account(account_id: UUID, db: Session = Depends(get_db)):
    """Get account by ID"""
    service = AccountService(db)
    account = service.get_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.get("/slug/{slug}", response_model=AccountResponse)
async def get_account_by_slug(slug: str, db: Session = Depends(get_db)):
    """Get account by slug"""
    service = AccountService(db)
    account = service.get_account_by_slug(slug)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.put("/{account_id}", response_model=AccountResponse)
async def update_account(
    account_id: UUID,
    account_data: AccountUpdate,
    db: Session = Depends(get_db)
):
    """Update account"""
    service = AccountService(db)
    account = service.update_account(account_id, account_data)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(account_id: UUID, db: Session = Depends(get_db)):
    """Delete account"""
    service = AccountService(db)
    success = service.delete_account(account_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")


@router.post("/{account_id}/activate", response_model=AccountResponse)
async def activate_account(account_id: UUID, db: Session = Depends(get_db)):
    """Activate an account"""
    service = AccountService(db)
    account = service.activate_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.post("/{account_id}/suspend", response_model=AccountResponse)
async def suspend_account(account_id: UUID, db: Session = Depends(get_db)):
    """Suspend an account"""
    service = AccountService(db)
    account = service.suspend_account(account_id)
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account


@router.get("/{account_id}/stats")
async def get_account_stats(account_id: UUID, db: Session = Depends(get_db)):
    """Get account statistics"""
    service = AccountService(db)
    stats = service.get_account_stats(account_id)
    if not stats:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return stats


# ============================================================================
# SIGNUP REQUEST ENDPOINTS
# ============================================================================

@router.post("/signup-requests", response_model=AccountSignupRequestResponse, status_code=status.HTTP_201_CREATED)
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


@router.get("/signup-requests", response_model=AccountSignupRequestListResponse)
async def list_signup_requests(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status: Optional[SignupRequestStatus] = None,
    db: Session = Depends(get_db)
):
    """List signup requests (admin only)"""
    service = AccountService(db)
    return service.list_signup_requests(skip=skip, limit=limit, status=status)


@router.get("/signup-requests/{request_id}", response_model=AccountSignupRequestResponse)
async def get_signup_request(request_id: UUID, db: Session = Depends(get_db)):
    """Get signup request by ID (admin only)"""
    service = AccountService(db)
    signup_request = service.get_signup_request(request_id)
    if not signup_request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
    return signup_request


@router.put("/signup-requests/{request_id}", response_model=AccountSignupRequestResponse)
async def update_signup_request(
    request_id: UUID,
    request_data: AccountSignupRequestUpdate,
    db: Session = Depends(get_db)
):
    """Update signup request (admin only)"""
    service = AccountService(db)
    signup_request = service.update_signup_request(request_id, request_data)
    if not signup_request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
    return signup_request


@router.post("/signup-requests/{request_id}/approve", response_model=AccountSignupRequestResponse)
async def approve_signup_request(
    request_id: UUID,
    review_notes: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Approve a signup request (admin only)"""
    service = AccountService(db)
    try:
        signup_request = service.approve_signup_request(request_id, reviewed_by=None, review_notes=review_notes)
        if not signup_request:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/signup-requests/{request_id}/reject", response_model=AccountSignupRequestResponse)
async def reject_signup_request(
    request_id: UUID,
    rejection_reason: str,
    review_notes: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Reject a signup request (admin only)"""
    service = AccountService(db)
    try:
        signup_request = service.reject_signup_request(request_id, reviewed_by=None, rejection_reason=rejection_reason, review_notes=review_notes)
        if not signup_request:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return signup_request
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/signup-requests/{request_id}/provision", response_model=AccountResponse)
async def provision_account_from_request(
    request_id: UUID,
    db: Session = Depends(get_db)
):
    """Provision an account from an approved signup request (admin only)"""
    service = AccountService(db)
    try:
        account = service.provision_account_from_request(request_id, provisioned_by=None)
        if not account:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup request not found")
        return account
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ============================================================================
# ACCOUNT ADMIN ENDPOINTS
# ============================================================================

@router.post("/{account_id}/admins", response_model=AccountAdminResponse, status_code=status.HTTP_201_CREATED)
async def create_account_admin(
    account_id: UUID,
    admin_data: AccountAdminCreate,
    db: Session = Depends(get_db)
):
    """Create an account admin"""
    service = AccountService(db)
    admin = service.create_account_admin(admin_data, account_id)
    return admin


@router.get("/{account_id}/admins", response_model=AccountAdminListResponse)
async def list_account_admins(
    account_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """List account admins"""
    service = AccountService(db)
    return service.list_account_admins(account_id, skip=skip, limit=limit)


@router.get("/admins/{admin_id}", response_model=AccountAdminResponse)
async def get_account_admin(admin_id: UUID, db: Session = Depends(get_db)):
    """Get account admin by ID"""
    service = AccountService(db)
    admin = service.get_account_admin(admin_id)
    if not admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account admin not found")
    return admin


# ============================================================================
# ACCOUNT INVITATION ENDPOINTS
# ============================================================================

@router.post("/{account_id}/invitations", response_model=AccountInvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_account_invitation(
    account_id: UUID,
    invitation_data: AccountInvitationCreate,
    db: Session = Depends(get_db)
):
    """Create an account invitation"""
    service = AccountService(db)
    invitation = service.create_account_invitation(invitation_data, account_id)
    return invitation


@router.get("/{account_id}/invitations", response_model=AccountInvitationListResponse)
async def list_account_invitations(
    account_id: UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """List account invitations"""
    service = AccountService(db)
    return service.list_account_invitations(account_id, skip=skip, limit=limit)


@router.get("/invitations/{invitation_id}", response_model=AccountInvitationResponse)
async def get_account_invitation(invitation_id: UUID, db: Session = Depends(get_db)):
    """Get account invitation by ID"""
    service = AccountService(db)
    invitation = service.get_account_invitation(invitation_id)
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account invitation not found")
    return invitation 